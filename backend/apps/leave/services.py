"""Leave business logic (F08; BR-17…BR-22, BR-36, D-33, D-35, D-38, D-54). Views stay thin.

Locking: a request is created under a lock on the Employee row (no two overlapping requests can
slip in side by side) and every balance change locks the LeaveBalance row (`select_for_update`),
so two concurrent submits or approvals can never both spend the same days (BR-19, T-20). Lock
order is always employee/request → balances in year order.

Years (D-54): a request may cross 31 Dec; its working days are split per calendar year and each
part is checked, reserved, deducted, released and restored against that year's balance. A missing
balance for the current or next year is granted on demand (lazy grant)."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.db import transaction

from apps.accounts.models import Role
from apps.audit.services import log_action
from apps.core.exceptions import BusinessRuleError
from apps.core.transitions import transition
from apps.employees.models import Employee, EmployeeStatus
from apps.offboarding.selectors import employment_end_date, employment_window
from apps.recruitment.services import business_today

from .calculations import (
    count_working_days,
    company_holidays,
    prorated_entitlement,
    working_days_by_year,
)
from .models import (
    ACTIVE_LEAVE_STATUSES,
    LEAVE_TRANSITIONS,
    LeaveBalance,
    LeaveLedger,
    LeaveRequest,
    LeaveStatus,
    LeaveType,
    LedgerKind,
    PublicHoliday,
)

ELIGIBLE_EMPLOYEE_STATUSES = (EmployeeStatus.ONBOARDING, EmployeeStatus.ACTIVE)
# D-53: an employee in their notice period (offboarding) keeps working until their last_day.
WORKING_EMPLOYEE_STATUSES = (*ELIGIBLE_EMPLOYEE_STATUSES, EmployeeStatus.OFFBOARDING)
ZERO = Decimal("0.0")


def _fmt(days) -> str:
    """3.0 → "3", 2.5 → "2.5" (for messages)."""
    value = Decimal(days).normalize()
    return f"{value:f}"


def _field_error(field: str, message: str) -> BusinessRuleError:
    return BusinessRuleError("validation_error", message, fields={field: [message]}, status=400)


def _forbidden(message: str) -> BusinessRuleError:
    return BusinessRuleError("forbidden", message, status=403)


def ensure_eligible(employee: Employee, on: date | None = None) -> None:
    """Onboarding, active and offboarding employees request leave or clock in (BR-18, BR-23, D-53).
    `on` (a business date, e.g. today's clock-in): an offboarding employee is not eligible after
    their last_day."""
    if employee.status not in WORKING_EMPLOYEE_STATUSES:
        raise BusinessRuleError(
            "employee_not_eligible",
            f"Employee is {employee.status}; only onboarding, active or offboarding employees can do this.",
        )
    if employee.status == EmployeeStatus.OFFBOARDING and on is not None:
        last_day = employment_end_date(employee)
        if last_day is not None and on > last_day:
            raise BusinessRuleError("employee_not_eligible", f"Employment ended on {last_day}.")


def validate_within_employment(employee: Employee, end_date: date) -> None:
    """D-53: an offboarding employee's leave must end on or before their last_day (400 on end_date)."""
    if employee.status != EmployeeStatus.OFFBOARDING:
        return
    last_day = employment_end_date(employee)
    if last_day is not None and end_date > last_day:
        raise _field_error("end_date", f"Leave must end on or before your last day ({last_day}).")


# --- balances & ledger (BR-22, D-33) ---------------------------------------------------------------


def _ledger(balance, kind, days, *, actor=None, request=None, note="") -> LeaveLedger:
    return LeaveLedger.objects.create(
        company_id=balance.company_id,
        balance=balance,
        request=request,
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        kind=kind,
        days=days,
        note=note,
    )


def grant_balance(employee: Employee, leave_type: LeaveType, year: int, entitled, *, actor=None, note=""):
    """Create the (employee, type, year) balance with a `grant` ledger entry. Idempotent: an existing
    balance is returned untouched. Returns (balance, created).

    The Employee row is locked first, so every grant (hire hook, command, lazy grant D-54) keeps the
    module's lock order employee → balance. Without it a preview's grant could deadlock with a
    submit: the submit holds the employee lock and waits on the uncommitted balance row, while that
    row's FK check waits for a share lock on the same employee."""
    with transaction.atomic():
        Employee.objects.select_for_update().only("pk").get(pk=employee.pk)
        balance, created = LeaveBalance.objects.get_or_create(
            employee=employee,
            leave_type=leave_type,
            year=year,
            defaults={"company_id": employee.company_id, "entitled": entitled},
        )
        if created:
            _ledger(balance, LedgerKind.GRANT, entitled, actor=actor, note=note or f"{year} entitlement")
    return balance, created


def balance_types(company_id):
    return LeaveType.objects.filter(company_id=company_id, requires_balance=True)


def grant_initial_balances(employee: Employee, actor=None) -> list[LeaveBalance]:
    """D-33: on hire, one balance per balance-requiring type for max(hire year, current year),
    prorated when hired in that year. Called from employees.services.on_employee_created."""
    year = max(employee.hire_date.year, business_today().year)
    balances = []
    for leave_type in balance_types(employee.company_id):
        entitled = prorated_entitlement(leave_type.annual_days, employee.hire_date, year)
        balance, _ = grant_balance(employee, leave_type, year, entitled, actor=actor, note=f"{year} entitlement (hire)")
        balances.append(balance)
    return balances


def grant_leave_year(year: int, *, company=None, actor=None) -> int:
    """`manage.py grant_leave_year <year>`: give every onboarding/active employee hired on or before
    that year a balance per balance-requiring type (prorated if hired in it). Idempotent.
    Returns the number of balances created."""
    employees = Employee.objects.filter(status__in=ELIGIBLE_EMPLOYEE_STATUSES, hire_date__year__lte=year)
    if company is not None:
        employees = employees.filter(company=company)
    created_count = 0
    types_by_company: dict = {}
    for employee in employees.order_by("company_id", "id"):
        if employee.company_id not in types_by_company:
            types_by_company[employee.company_id] = list(balance_types(employee.company_id))
        for leave_type in types_by_company[employee.company_id]:
            entitled = prorated_entitlement(leave_type.annual_days, employee.hire_date, year)
            _, created = grant_balance(employee, leave_type, year, entitled, actor=actor)
            created_count += created
    return created_count


def _locked_balance(employee_id, leave_type_id, year):
    return (
        LeaveBalance.objects.select_for_update()
        .filter(employee_id=employee_id, leave_type_id=leave_type_id, year=year)
        .first()
    )


def last_request_year() -> int:
    """D-54: leave can be requested for the current and the next calendar year."""
    return business_today().year + 1


def eligible_for_year(employee: Employee, year: int) -> bool:
    """D-54: working (onboarding/active/offboarding), hired on/before `year`, not leaving before it."""
    if employee.status not in WORKING_EMPLOYEE_STATUSES or employee.hire_date.year > year:
        return False
    last_day = employment_end_date(employee)
    return last_day is None or last_day.year >= year


def balance_for(employee: Employee, leave_type: LeaveType, year: int, *, lock: bool) -> LeaveBalance | None:
    """The (employee, type, year) balance, row-locked when `lock`. Lazy grant (D-54): when it is
    missing for the current or next year and the employee is eligible that year, it is created
    here, in the caller's transaction, with the annual entitlement (prorated only if hired that
    year), a `grant` ledger entry and a system audit entry. Two first requests at once cannot both
    create it: grant_balance re-checks under the employee lock (and the unique (employee, type,
    year) constraint stays the last line of defence)."""

    def fetch():
        rows = LeaveBalance.objects.filter(employee_id=employee.pk, leave_type_id=leave_type.pk, year=year)
        return (rows.select_for_update() if lock else rows).first()

    balance = fetch()
    if balance is not None or not business_today().year <= year <= last_request_year():
        return balance
    if not eligible_for_year(employee, year):
        return None
    entitled = prorated_entitlement(leave_type.annual_days, employee.hire_date, year)
    balance, created = grant_balance(employee, leave_type, year, entitled, note=f"{year} entitlement (on demand)")
    if created:
        log_action(
            actor=None,  # system action
            action="leavebalance.granted",
            entity="LeaveBalance",
            entity_id=balance.pk,
            changes={
                "employee": employee.pk,
                "leave_type": leave_type.pk,
                "year": year,
                "entitled": str(entitled),
                "source": "on_demand",
            },
            company_id=employee.company_id,
        )
    return fetch() if lock else balance


def _insufficient(days, available, year) -> BusinessRuleError:
    return BusinessRuleError(
        "insufficient_balance",
        f"Requested {_fmt(days)} days from the {year} balance but only {_fmt(max(available, ZERO))} are available.",
        fields={"end_date": [f"Exceeds the available {year} balance."]},
    )


def _request_split(request, add_kind, sub_kind) -> dict[int, Decimal]:
    """Days the request holds per balance year (D-54), in year order. Within one year: `days`.
    Across years: from its ledger (`add_kind` − `sub_kind`: reserve − release while pending,
    deduct − restore once approved), so later steps give back exactly what was taken per year even
    if a holiday is added afterwards. No ledger at all (a row written outside the service): the
    calendar split."""
    if request.start_date.year == request.end_date.year:
        return {request.start_date.year: request.days}
    entries = list(request.ledger.values_list("balance__year", "kind", "days"))
    if not entries:
        split = working_days_by_year(request.company_id, request.start_date, request.end_date)
        return {year: Decimal(days) for year, days in split.items()}
    totals: dict[int, Decimal] = defaultdict(Decimal)
    for year, kind, days in entries:
        if kind == add_kind:
            totals[year] += days
        elif kind == sub_kind:
            totals[year] -= days
    return {year: days for year, days in sorted(totals.items()) if days > 0}


# --- request validation & preview (BR-17, BR-18) ---------------------------------------------------


def validate_range(start_date: date, end_date: date) -> None:
    """end ≥ start (BR-18) and nothing past next year (D-54): shared by create and preview.
    A request may cross 31 Dec (D-54 supersedes D-34)."""
    if end_date < start_date:
        raise _field_error("end_date", "End date must be on or after the start date.")
    last_year = last_request_year()
    message = f"Leave can only be requested up to the end of {last_year}."
    if start_date.year > last_year:
        raise _field_error("start_date", message)
    if end_date.year > last_year:
        raise _field_error("end_date", message)


def validate_dates(start_date: date, end_date: date, *, allow_past: bool) -> None:
    validate_range(start_date, end_date)
    if not allow_past and start_date < business_today():
        raise _field_error("start_date", "Start date cannot be in the past.")


@dataclass(frozen=True)
class YearPreview:
    year: int
    working_days: int
    available: Decimal | None  # None: the type has no balance (Unpaid)
    enough: bool


@dataclass(frozen=True)
class Preview:
    working_days: int  # total over all years
    available: Decimal | None  # sum of the years' available days; None: the type has no balance
    enough: bool  # every year covers its own part
    years: tuple[YearPreview, ...]  # per calendar year that has working days, in year order (D-54)


def preview(employee: Employee, leave_type: LeaveType, start_date: date, end_date: date) -> Preview:
    """What a submit would count (BR-17) and whether each year's balance covers its part (BR-19,
    D-54). Same range rules as create (BR-18); the past-date rule is left to submit. Its only write
    is the lazy grant of a missing current/next-year balance (D-54)."""
    validate_range(start_date, end_date)
    validate_within_employment(employee, end_date)
    split = working_days_by_year(employee.company_id, start_date, end_date)
    total = sum(split.values())
    if not leave_type.requires_balance:
        return Preview(total, None, True, tuple(YearPreview(y, d, None, True) for y, d in split.items()))
    rows = []
    with transaction.atomic():
        for year, days in split.items():
            balance = balance_for(employee, leave_type, year, lock=False)
            available = balance.available if balance else ZERO
            rows.append(YearPreview(year, days, available, days <= available))
    available = sum((row.available for row in rows), ZERO)
    return Preview(total, available, all(row.enough for row in rows), tuple(rows))


def find_overlap(employee: Employee, start_date: date, end_date: date, *, exclude_pk=None):
    queryset = LeaveRequest.objects.filter(
        employee=employee,
        status__in=ACTIVE_LEAVE_STATUSES,
        start_date__lte=end_date,
        end_date__gte=start_date,
    )
    if exclude_pk is not None:
        queryset = queryset.exclude(pk=exclude_pk)
    return queryset.first()


def _audit(request: LeaveRequest, actor, action: str, changes: dict, ip=None):
    log_action(
        actor=actor,
        action=action,
        entity="LeaveRequest",
        entity_id=request.pk,
        changes=changes,
        ip=ip,
        company_id=request.company_id,
    )


# --- create (BR-17…BR-19) ---------------------------------------------------------------------------


def create_request(
    *,
    actor,
    employee: Employee,
    leave_type: LeaveType,
    start_date: date,
    end_date: date,
    reason: str = "",
    ip=None,
) -> LeaveRequest:
    """Own request, or HR for any employee of the company (HR may backdate, BR-18). Days are counted
    here (BR-17). A balance-requiring type reserves the days (pending += days, ledger `reserve`)."""
    is_hr = actor.role == Role.HR_ADMIN
    if employee.user_id != actor.pk and not is_hr:
        raise _forbidden("You can only request leave for yourself.")
    if leave_type.company_id != employee.company_id:  # defence in depth (BR-37)
        raise _field_error("leave_type", "Invalid pk.")
    validate_dates(start_date, end_date, allow_past=is_hr)

    with transaction.atomic():
        employee = Employee.objects.select_for_update().get(pk=employee.pk)
        ensure_eligible(employee)
        validate_within_employment(employee, end_date)
        split = {y: Decimal(d) for y, d in working_days_by_year(employee.company_id, start_date, end_date).items()}
        days = sum(split.values(), ZERO)
        if days < 1:
            raise _field_error("end_date", "The selected dates contain no working days.")
        overlap = find_overlap(employee, start_date, end_date)
        if overlap is not None:
            raise BusinessRuleError(
                "leave_overlap",
                f"Overlaps your {overlap.status} leave {overlap.start_date} → {overlap.end_date}.",
                fields={"start_date": ["Overlaps another leave request."]},
            )

        reservations = []  # (balance, days) per year, locked in year order (D-54)
        if leave_type.requires_balance:
            for year, year_days in split.items():
                balance = balance_for(employee, leave_type, year, lock=True)
                available = balance.available if balance else ZERO
                if year_days > available:
                    raise _insufficient(year_days, available, year)
                reservations.append((balance, year_days))

        request = LeaveRequest.objects.create(
            company_id=employee.company_id,
            employee=employee,
            leave_type=leave_type,
            start_date=start_date,
            end_date=end_date,
            days=days,
            reason=reason,
            created_by=actor,
        )
        for balance, year_days in reservations:
            balance.pending += year_days
            balance.save(update_fields=["pending", "updated_at"])
            _ledger(balance, LedgerKind.RESERVE, year_days, actor=actor, request=request, note="Leave requested")
        _audit(
            request,
            actor,
            "leaverequest.created",
            {
                "employee": employee.pk,
                "leave_type": leave_type.pk,
                "start_date": str(start_date),
                "end_date": str(end_date),
                "days": str(days),
                "status": LeaveStatus.PENDING,
            },
            ip,
        )
    return request


# --- approve / reject / cancel (BR-19…BR-22, D-38) -------------------------------------------------


def can_decide(user, request: LeaveRequest) -> bool:
    """D-38: HR, or a Hiring Manager who is the employee's manager; never the requester (BR-20)."""
    employee = request.employee
    if employee.user_id == user.pk:
        return False
    if user.role == Role.HR_ADMIN:
        return True
    return (
        user.role == Role.HIRING_MANAGER
        and employee.manager_id is not None
        and employee.manager.user_id == user.pk
    )


def can_cancel(user, request: LeaveRequest) -> bool:
    return request.employee.user_id == user.pk or user.role == Role.HR_ADMIN


def _check_decider(actor, request: LeaveRequest) -> None:
    if request.employee.user_id == actor.pk:
        raise _forbidden("You cannot approve or reject your own leave request.")
    if not can_decide(actor, request):
        raise _forbidden("Only the employee's manager or HR can decide this request.")


def _lock_request(request: LeaveRequest) -> LeaveRequest:
    return (
        LeaveRequest.objects.select_for_update(of=("self",))
        .select_related("employee__manager", "leave_type")
        .get(pk=request.pk)
    )


def _decide(request, actor, to_status, note, ip):
    request.decided_by = actor
    request.decision_note = note
    request.save(update_fields=["decided_by", "decision_note", "updated_at"])
    transition(
        request,
        to_status,
        actor,
        LEAVE_TRANSITIONS,
        ip=ip,
        extra_changes={"decision_note": note} if note else None,
    )
    return request


def approve(request: LeaveRequest, actor, note: str = "", ip=None) -> LeaveRequest:
    """pending → approved. Re-checks the balance under its row lock (BR-19, T-20): pending −= days,
    used += days, ledger `release` + `deduct`."""
    with transaction.atomic():
        request = _lock_request(request)
        _check_decider(actor, request)
        if request.status != LeaveStatus.PENDING:
            raise BusinessRuleError(
                "invalid_transition", f"LeaveRequest cannot move from '{request.status}' to 'approved'."
            )
        if request.leave_type.requires_balance:
            for year, days in _request_split(request, LedgerKind.RESERVE, LedgerKind.RELEASE).items():
                balance = _locked_balance(request.employee_id, request.leave_type_id, year)
                if balance is None:
                    raise _insufficient(days, ZERO, year)
                new_pending = balance.pending - days
                new_used = balance.used + days
                # The reservation must still be there and the days must still fit (last check before the DB one).
                if new_pending < 0 or new_used + new_pending > balance.entitled:
                    raise _insufficient(days, balance.entitled - balance.used - max(new_pending, ZERO), year)
                balance.pending, balance.used = new_pending, new_used
                balance.save(update_fields=["pending", "used", "updated_at"])
                _ledger(balance, LedgerKind.RELEASE, days, actor=actor, request=request, note="Approved")
                _ledger(balance, LedgerKind.DEDUCT, days, actor=actor, request=request, note="Approved")
        return _decide(request, actor, LeaveStatus.APPROVED, note, ip)


def _release_pending(request, actor, note):
    if not request.leave_type.requires_balance:
        return
    for year, days in _request_split(request, LedgerKind.RESERVE, LedgerKind.RELEASE).items():
        balance = _locked_balance(request.employee_id, request.leave_type_id, year)
        if balance is None:
            continue
        balance.pending = max(ZERO, balance.pending - days)
        balance.save(update_fields=["pending", "updated_at"])
        _ledger(balance, LedgerKind.RELEASE, days, actor=actor, request=request, note=note)


def reject(request: LeaveRequest, actor, note: str = "", ip=None) -> LeaveRequest:
    """pending → rejected; the reserved days are released."""
    with transaction.atomic():
        request = _lock_request(request)
        _check_decider(actor, request)
        if request.status != LeaveStatus.PENDING:
            raise BusinessRuleError(
                "invalid_transition", f"LeaveRequest cannot move from '{request.status}' to 'rejected'."
            )
        _release_pending(request, actor, "Rejected")
        return _decide(request, actor, LeaveStatus.REJECTED, note, ip)


def cancel(request: LeaveRequest, actor, ip=None) -> LeaveRequest:
    """Owner or HR. pending → cancelled (release). approved → cancelled only while the start date is
    in the future (BR-21): used −= days, ledger `restore`; already started → invalid_transition."""
    with transaction.atomic():
        request = _lock_request(request)
        if not can_cancel(actor, request):
            raise _forbidden("Only the employee or HR can cancel this request.")
        if request.status == LeaveStatus.PENDING:
            _release_pending(request, actor, "Cancelled")
        elif request.status == LeaveStatus.APPROVED:
            if request.start_date <= business_today():
                raise BusinessRuleError(
                    "invalid_transition", "Approved leave can only be cancelled before it starts."
                )
            _restore_used(request, _used_split(request), actor, "Cancelled")
        return transition(request, LeaveStatus.CANCELLED, actor, LEAVE_TRANSITIONS, ip=ip)


def _used_split(request: LeaveRequest) -> dict[int, Decimal]:
    """Days an approved request has deducted per year (D-54); {} for a type without balance."""
    if not request.leave_type.requires_balance:
        return {}
    return _request_split(request, LedgerKind.DEDUCT, LedgerKind.RESTORE)


def _restore_used(request: LeaveRequest, by_year: dict[int, Decimal], actor, note) -> None:
    """used −= days for each year's balance, with a `restore` ledger entry per year."""
    if not request.leave_type.requires_balance:
        return
    for year, days in sorted(by_year.items()):
        if days <= 0:
            continue
        balance = _locked_balance(request.employee_id, request.leave_type_id, year)
        if balance is not None:
            balance.used = max(ZERO, balance.used - days)
            balance.save(update_fields=["used", "updated_at"])
            _ledger(balance, LedgerKind.RESTORE, days, actor=actor, request=request, note=note)


def settle_leave_on_exit(employee: Employee, last_day: date, actor, ip=None) -> dict:
    """Offboarding completion (BR-32, D-51), inside the caller's transaction. System action: BR-21's
    "before start" rule does not apply.
    - pending → cancelled, reservation released;
    - approved starting after last_day → cancelled, used days restored (ledger `restore`);
    - approved straddling last_day → truncated to end on last_day, days recomputed, the difference
      restored; a truncation left with 0 working days is cancelled instead."""
    note = f"Employment ended {last_day}"
    counts = {"cancelled": 0, "truncated": 0}
    requests = (
        LeaveRequest.objects.select_for_update(of=("self",))
        .select_related("leave_type")
        .filter(employee=employee, status__in=ACTIVE_LEAVE_STATUSES)
        .order_by("start_date", "id")
    )
    for request in requests:
        if request.status == LeaveStatus.PENDING:
            _release_pending(request, actor, note)
        elif request.end_date <= last_day:
            continue  # taken within employment: kept as is
        elif request.start_date <= last_day:
            kept = working_days_by_year(request.company_id, request.start_date, last_day)
            new_days = Decimal(sum(kept.values()))
            if new_days > 0:
                before = {"end_date": str(request.end_date), "days": str(request.days)}
                held = _used_split(request)
                _restore_used(request, {y: d - kept.get(y, 0) for y, d in held.items()}, actor, note)
                request.end_date, request.days = last_day, new_days
                request.save(update_fields=["end_date", "days", "updated_at"])
                _audit(
                    request,
                    actor,
                    "leaverequest.truncated",
                    {
                        "end_date": [before["end_date"], str(last_day)],
                        "days": [before["days"], str(new_days)],
                        "reason": "offboarding",
                    },
                    ip,
                )
                counts["truncated"] += 1
                continue
            _restore_used(request, _used_split(request), actor, note)
        else:
            _restore_used(request, _used_split(request), actor, note)
        transition(
            request, LeaveStatus.CANCELLED, actor, LEAVE_TRANSITIONS, ip=ip, extra_changes={"reason": "offboarding"}
        )
        counts["cancelled"] += 1
    return counts


# --- delete guards (D-35) ----------------------------------------------------------------------------


def leave_type_in_use(leave_type: LeaveType) -> bool:
    return leave_type.balances.exists() or leave_type.requests.exists()


def holiday_in_use(holiday: PublicHoliday) -> bool:
    return LeaveRequest.objects.filter(
        company_id=holiday.company_id,
        status__in=ACTIVE_LEAVE_STATUSES,
        start_date__lte=holiday.date,
        end_date__gte=holiday.date,
    ).exists()


def ensure_leave_type_editable(leave_type: LeaveType, data: dict) -> None:
    """Switching `requires_balance` on a type in use would strand reservations (D-35)."""
    changed = "requires_balance" in data and data["requires_balance"] != leave_type.requires_balance
    if changed and leave_type_in_use(leave_type):
        raise BusinessRuleError("in_use", "requires_balance cannot change on a leave type that is in use.")


def ensure_holiday_editable(holiday: PublicHoliday, data: dict) -> None:
    """Moving a holiday out from under a pending/approved request is the same as deleting it (D-35)."""
    if "date" in data and data["date"] != holiday.date and holiday_in_use(holiday):
        raise BusinessRuleError(
            "in_use", "A pending or approved leave request covers this holiday; its date cannot change."
        )


def audit_setting(obj, actor, verb: str, changes: dict, ip=None) -> None:
    """Leave types and holidays are business settings: every change is audited (BR-36)."""
    log_action(
        actor=actor,
        action=f"{type(obj).__name__.lower()}.{verb}",
        entity=type(obj).__name__,
        entity_id=obj.pk,
        changes={k: str(v) if not isinstance(v, (bool, int, str, type(None))) else v for k, v in changes.items()},
        ip=ip,
        company_id=obj.company_id,
    )


def delete_leave_type(leave_type: LeaveType, actor, ip=None) -> None:
    if leave_type_in_use(leave_type):
        raise BusinessRuleError("in_use", "This leave type has balances or requests and cannot be deleted.")
    _delete_audited(leave_type, actor, ip, {"name": leave_type.name})


def delete_holiday(holiday: PublicHoliday, actor, ip=None) -> None:
    if holiday_in_use(holiday):
        raise BusinessRuleError(
            "in_use", "A pending or approved leave request covers this holiday; it cannot be deleted."
        )
    _delete_audited(holiday, actor, ip, {"date": str(holiday.date), "name": holiday.name})


def _delete_audited(obj, actor, ip, changes):
    with transaction.atomic():
        audit_setting(obj, actor, "deleted", changes, ip)  # before delete: obj.pk is cleared after
        obj.delete()


# --- reads used by attendance / payroll (S4) -------------------------------------------------------


def approved_leave_on(employee: Employee, day: date) -> LeaveRequest | None:
    return LeaveRequest.objects.filter(
        employee=employee, status=LeaveStatus.APPROVED, start_date__lte=day, end_date__gte=day
    ).first()


def month_bounds(month: date) -> tuple[date, date]:
    first = month.replace(day=1)
    following = date(first.year + (first.month == 12), first.month % 12 + 1, 1)
    return first, date.fromordinal(following.toordinal() - 1)


def unpaid_leave_days(employee: Employee, month: date) -> Decimal:
    """Payroll input (SPEC §6): working days inside `month` of the employee's approved leave of
    non-paid types (holidays and weekends excluded), counted only inside the employment window
    [hire_date, employment_end_date] (D-52) so a final month is never double-deducted."""
    first, last = employment_window(employee, *month_bounds(month))
    if first > last:
        return Decimal(0)
    holidays = company_holidays(employee.company_id, first, last)
    total = 0
    requests = LeaveRequest.objects.filter(
        employee=employee,
        status=LeaveStatus.APPROVED,
        leave_type__is_paid=False,
        start_date__lte=last,
        end_date__gte=first,
    )
    for request in requests:
        total += count_working_days(max(request.start_date, first), min(request.end_date, last), holidays)
    return Decimal(total)
