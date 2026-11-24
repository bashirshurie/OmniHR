"""Payroll workflow (F10; BR-26…BR-30). Views stay thin; every rule lives here.

Concurrency: every write (generate, recalculate, input edit, submit, approve, return) runs in one
transaction and takes the period row with SELECT … FOR UPDATE first, so an input edit and an
approval are serialised: the edit either commits before the approval reads the period, or it
sees the period approved and fails with `payroll_locked`."""

import csv
import io
from datetime import date

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.audit.services import log_action
from apps.attendance.services import overtime_hours
from apps.core.exceptions import BusinessRuleError
from apps.core.transitions import transition
from apps.employees.models import Employee, EmployeeStatus
from apps.leave.calculations import working_days
from apps.leave.services import month_bounds, unpaid_leave_days
from apps.offboarding import selectors as offboarding_selectors

from .calculations import NegativeNetError, calculate, money
from .models import PAYROLL_TRANSITIONS, PayrollInput, PayrollPeriod, PayrollStatus, payroll_locked

PAYABLE_STATUSES = (EmployeeStatus.ONBOARDING, EmployeeStatus.ACTIVE, EmployeeStatus.OFFBOARDING)
MANUAL_FIELDS = ("allowances", "other_deductions", "note")
AUTO_FIELDS = (
    "employee_name",
    "employee_no",
    "department_name",
    "job_title",
    "working_days",
    "days_worked",
    "base",
    "overtime_hours",
    "unpaid_days",
)
TOTAL_FIELDS = ("overtime_pay", "unpaid_deduction", "gross", "tax", "net")


# --- helpers -------------------------------------------------------------------------------


def employment_end_date(employee: Employee) -> date | None:
    """Last day of employment: the last_day of an initiated or completed offboarding (BR-32, D-52)."""
    return offboarding_selectors.employment_end_date(employee)


def _lock_period(period) -> PayrollPeriod:
    return PayrollPeriod.objects.select_for_update().get(pk=getattr(period, "pk", period))


def _require_draft(period: PayrollPeriod, what: str = "Payroll inputs"):
    """BR-28 / BR-29: approved → payroll_locked; in_review → invalid_transition."""
    if period.status == PayrollStatus.APPROVED:
        raise payroll_locked()
    if period.status != PayrollStatus.DRAFT:
        raise BusinessRuleError(
            "invalid_transition", f"{what} can be changed only while the period is draft (it is {period.status})."
        )


def _payable_employees(company_id, first: date, last: date) -> list[Employee]:
    """BR-26: everyone employed during the month (hired on or before its last day, not ended
    before its first day). A terminated employee is paid only for the month(s) up to their
    offboarding last_day (D-52, T-31); without one they are never payable."""
    employees = (
        Employee.objects.filter(
            company_id=company_id, hire_date__lte=last, status__in=(*PAYABLE_STATUSES, EmployeeStatus.TERMINATED)
        )
        .select_related("user", "department")
        .order_by("employee_no", "id")
    )
    result = []
    for employee in employees:
        end = employment_end_date(employee)
        if employee.status == EmployeeStatus.TERMINATED and end is None:
            continue
        if end is None or end >= first:
            result.append(employee)
    return result


def _auto_values(employee: Employee, first: date, last: date, month_working_days: int) -> dict:
    end = employment_end_date(employee)
    start = max(employee.hire_date, first)
    stop = min(end, last) if end else last
    return {
        "employee_name": employee.user.full_name,
        "employee_no": employee.employee_no,
        "department_name": employee.department.name,
        "job_title": employee.job_title,
        "working_days": month_working_days,
        "days_worked": working_days(employee.company_id, start, stop) if start <= stop else 0,
        "base": employee.base_salary,
        "overtime_hours": overtime_hours(employee, first),
        "unpaid_days": unpaid_leave_days(employee, first),
    }


def _apply_totals(item: PayrollInput) -> None:
    """Recompute overtime_pay … net from the input's own fields (SPEC §6). Raises NegativeNetError."""
    result = calculate(
        base_salary=item.base,
        working_days=item.working_days,
        days_worked=item.days_worked,
        overtime_hours=item.overtime_hours,
        unpaid_days=item.unpaid_days,
        allowances=item.allowances,
        other_deductions=item.other_deductions,
        tax_rate=settings.PAYROLL_TAX_RATE,
    )
    for name in TOTAL_FIELDS:
        setattr(item, name, result[name])


def _negative_net_error(employee_nos: list[str]) -> BusinessRuleError:
    listed = ", ".join(employee_nos)
    return BusinessRuleError(
        "negative_net",
        f"Net pay would be below zero for: {listed}. Nothing was changed.",
        fields={"net": [f"Net pay would be below zero for: {listed}."], "employee_no": employee_nos},
        status=400,
    )


def _audit(actor, action, period, changes, ip=None, entity="PayrollPeriod", entity_id=None):
    log_action(
        actor=actor,
        action=action,
        entity=entity,
        entity_id=entity_id if entity_id is not None else period.pk,
        changes=changes,
        ip=ip,
        company_id=period.company_id,
    )


def _sync_inputs(period: PayrollPeriod) -> dict:
    """Create / refresh the inputs of a draft period (caller holds the period lock). Manual fields
    of existing inputs are kept; inputs of employees no longer payable are removed. All or
    nothing: a negative net anywhere raises before the caller's transaction commits."""
    first, last = month_bounds(period.month)
    month_working_days = working_days(period.company_id, first, last)
    existing = {item.employee_id: item for item in period.inputs.select_for_update()}
    counts = {"created": 0, "updated": 0, "removed": 0}
    negative = []
    to_save = []
    payable_ids = set()
    for employee in _payable_employees(period.company_id, first, last):
        payable_ids.add(employee.pk)
        item = existing.get(employee.pk) or PayrollInput(
            company_id=period.company_id, period=period, employee=employee
        )
        for name, value in _auto_values(employee, first, last, month_working_days).items():
            setattr(item, name, value)
        try:
            _apply_totals(item)
        except NegativeNetError:
            negative.append(item.employee_no)
            continue
        to_save.append(item)
    if negative:
        raise _negative_net_error(negative)
    for item in to_save:
        counts["updated" if item.pk else "created"] += 1
        item.save()
    for employee_id, item in existing.items():
        if employee_id not in payable_ids:
            item.delete()
            counts["removed"] += 1
    return counts


# --- generate / recalculate ----------------------------------------------------------------


def generate_period(company, month: date, actor, ip=None) -> PayrollPeriod:
    """BR-26: one period per company and month, with one input per payable employee."""
    month = month.replace(day=1)
    company_id = getattr(company, "pk", company)
    try:
        with transaction.atomic():
            if PayrollPeriod.objects.filter(company_id=company_id, month=month).exists():
                raise _period_exists(month)
            period = PayrollPeriod.objects.create(company_id=company_id, month=month, prepared_by=actor)
            period = _lock_period(period)
            counts = _sync_inputs(period)
            _audit(actor, "payrollperiod.generated", period, {"month": f"{month:%Y-%m}", "inputs": counts["created"]}, ip)
            return period
    except IntegrityError as exc:  # a concurrent generate of the same month won the unique constraint
        if PayrollPeriod.objects.filter(company_id=company_id, month=month).exists():
            raise _period_exists(month) from exc
        raise


def _period_exists(month: date) -> BusinessRuleError:
    return BusinessRuleError(
        "period_exists",
        f"A payroll period for {month:%Y-%m} already exists.",
        fields={"month": [f"A payroll period for {month:%Y-%m} already exists."]},
    )


def recalculate(period: PayrollPeriod, actor, ip=None) -> PayrollPeriod:
    """Draft only: refresh auto fields and snapshots from attendance, leave and the employee;
    keep allowances / other_deductions / note."""
    with transaction.atomic():
        period = _lock_period(period)
        _require_draft(period, "Payroll inputs")
        counts = _sync_inputs(period)
        _audit(actor, "payrollperiod.recalculated", period, counts, ip)
        return period


# --- input edit ----------------------------------------------------------------------------


def update_input(item: PayrollInput, actor, data: dict, ip=None) -> PayrollInput:
    """BR-28: only allowances, other_deductions and note, only while the period is draft; the
    totals are recomputed here. net < 0 → 400 on the fields that were sent."""
    unknown = sorted(set(data) - set(MANUAL_FIELDS))
    if unknown:
        raise ValidationError({name: ["This field is read-only."] for name in unknown})
    with transaction.atomic():
        period = _lock_period(item.period_id)
        _require_draft(period)
        item = PayrollInput.objects.select_for_update().get(pk=item.pk)
        before = {name: getattr(item, name) for name in (*MANUAL_FIELDS, "gross", "tax", "net")}
        for name, value in data.items():
            setattr(item, name, money(value) if name != "note" else value)
        try:
            _apply_totals(item)
        except NegativeNetError as exc:
            message = f"Net pay cannot be below zero (it would be {money(exc.net)})."
            raise ValidationError({name: [message] for name in data if name != "note"} or {"net": [message]})
        item.save()
        changes = {
            name: [str(before[name]), str(getattr(item, name))]
            for name in before
            if before[name] != getattr(item, name)
        }
        if changes:
            _audit(actor, "payrollinput.updated", period, changes, ip, entity="PayrollInput", entity_id=item.pk)
        return item


# --- transitions (all through core.transitions.transition) --------------------------------


def submit(period: PayrollPeriod, actor, ip=None) -> PayrollPeriod:
    """draft → in_review (read-only from now on)."""
    with transaction.atomic():
        period = _lock_period(period)
        if period.status == PayrollStatus.APPROVED:
            raise payroll_locked()
        return transition(
            period, PayrollStatus.IN_REVIEW, actor, PAYROLL_TRANSITIONS, ip=ip,
            action="payrollperiod.submitted", set_fields={"submitted_at": timezone.now()},
        )


def approve(period: PayrollPeriod, actor, ip=None) -> PayrollPeriod:
    """in_review → approved 🔒 (BR-29). BR-30: never by the person who prepared the period."""
    with transaction.atomic():
        period = _lock_period(period)
        if period.status == PayrollStatus.APPROVED:
            raise payroll_locked()
        if actor.pk == period.prepared_by_id:
            raise BusinessRuleError(
                "forbidden", "The person who prepared this payroll cannot approve it (separation of duties).", status=403
            )
        return transition(
            period, PayrollStatus.APPROVED, actor, PAYROLL_TRANSITIONS, ip=ip,
            action="payrollperiod.approved",
            set_fields={"approved_at": timezone.now(), "approved_by": actor},
            extra_changes={"approved_by": actor.pk, "prepared_by": period.prepared_by_id},
        )


def return_period(period: PayrollPeriod, actor, note: str, ip=None) -> PayrollPeriod:
    """in_review → draft with a required comment (BR-28)."""
    note = (note or "").strip()
    if not note:
        raise ValidationError({"return_note": ["A comment is required when returning a payroll."]})
    with transaction.atomic():
        period = _lock_period(period)
        if period.status == PayrollStatus.APPROVED:
            raise payroll_locked()
        return transition(
            period, PayrollStatus.DRAFT, actor, PAYROLL_TRANSITIONS, ip=ip,
            action="payrollperiod.returned",
            set_fields={"return_note": note, "submitted_at": None},
            extra_changes={"return_note": note},
        )


# --- export --------------------------------------------------------------------------------

EXPORT_COLUMNS = (
    "employee_no", "employee_name", "department_name", "job_title", "working_days", "days_worked",
    "base", "prorated_base", "overtime_hours", "overtime_pay", "allowances", "unpaid_days",
    "unpaid_deduction", "gross", "tax", "other_deductions", "net", "note",
)


def _csv_safe(value) -> str:
    """Neutralise spreadsheet formulas (CSV injection) in free-text cells."""
    text = str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def export_csv(period: PayrollPeriod, actor, ip=None) -> str:
    """The period's inputs as CSV, from the snapshot fields (D-42). Audited (row count only)."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["period", *EXPORT_COLUMNS])
    rows = 0
    for item in period.inputs.order_by("employee_no", "id"):
        values = []
        for name in EXPORT_COLUMNS:
            value = getattr(item, name)
            values.append(_csv_safe(value) if isinstance(value, str) else value)
        writer.writerow([f"{period.month:%Y-%m}", *values])
        rows += 1
    _audit(actor, "payrollperiod.exported", period, {"rows": rows, "status": period.status}, ip)
    return buffer.getvalue()
