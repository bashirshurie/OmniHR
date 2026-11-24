"""Attendance business logic (F09; BR-23…BR-25, BR-36, D-36, D-37). Views stay thin."""

from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.audit.services import log_action
from apps.core.exceptions import BusinessRuleError
from apps.core.transitions import transition
from apps.employees.models import Employee
from apps.leave.calculations import WEEKDAY_CODES, iter_days, work_weekdays
from apps.leave.models import LeaveRequest, LeaveStatus, PublicHoliday
from apps.leave.services import approved_leave_on, ensure_eligible, month_bounds
from apps.offboarding.selectors import employment_window
from apps.recruitment.services import business_today

from .calculations import hours as calc_hours
from .calculations import overtime as calc_overtime
from .models import ATTENDANCE_TRANSITIONS, WORKED_STATUSES, Attendance, AttendanceStatus


def _employee_of(user) -> Employee:
    employee = Employee.objects.filter(user=user).first()
    if employee is None:
        raise BusinessRuleError("forbidden", "Your account has no employee record.", status=403)
    return employee


def _audit(record, actor, action, changes, ip=None):
    log_action(
        actor=actor,
        action=action,
        entity="Attendance",
        entity_id=record.pk,
        changes=changes,
        ip=ip,
        company_id=record.company_id,
    )


def effective_status(record: Attendance, today: date | None = None) -> str:
    """An open record of a past day is shown as incomplete (BR-24) until the cron closes it."""
    today = today or business_today()
    if record.status == AttendanceStatus.OPEN and record.date < today:
        return AttendanceStatus.INCOMPLETE
    return record.status


def record_overtime(record: Attendance) -> Decimal:
    if record.status in WORKED_STATUSES and record.hours is not None:
        return calc_overtime(record.hours)
    return Decimal("0.00")


# --- clock in / out (BR-23, BR-25) -----------------------------------------------------------------


def clock_in(actor, ip=None) -> Attendance:
    """The caller's record for today (Africa/Nairobi). Once per day (BR-23); not on a day of
    approved leave (BR-25); onboarding, active or offboarding employees, the latter up to their
    last_day (D-53)."""
    employee = _employee_of(actor)
    today = business_today()
    with transaction.atomic():
        employee = Employee.objects.select_for_update().get(pk=employee.pk)
        ensure_eligible(employee, on=today)
        if approved_leave_on(employee, today) is not None:
            raise BusinessRuleError("on_leave", "You are on approved leave today and cannot clock in.")
        if Attendance.objects.filter(employee=employee, date=today).exists():
            raise BusinessRuleError("already_clocked_in", "You have already clocked in today.")
        try:
            with transaction.atomic():
                record = Attendance.objects.create(
                    company_id=employee.company_id, employee=employee, date=today, clock_in=timezone.now()
                )
        except IntegrityError as exc:  # unique(employee, date): a concurrent clock-in
            raise BusinessRuleError("already_clocked_in", "You have already clocked in today.") from exc
        _audit(record, actor, "attendance.clock_in", {"date": str(today), "clock_in": record.clock_in.isoformat()}, ip)
    return record


def clock_out(actor, ip=None) -> Attendance:
    """Closes today's open record: hours (capped at 16) and status complete (BR-23). Not after an
    offboarding employee's last_day (D-53)."""
    employee = _employee_of(actor)
    today = business_today()
    ensure_eligible(employee, on=today)
    with transaction.atomic():
        record = Attendance.objects.select_for_update().filter(employee=employee, date=today).first()
        if record is None:
            raise BusinessRuleError("not_clocked_in", "You have not clocked in today.")
        if record.status != AttendanceStatus.OPEN:
            raise BusinessRuleError("already_clocked_out", "You have already clocked out today.")
        now = timezone.now()
        if now <= record.clock_in:
            raise BusinessRuleError(
                "validation_error",
                "Clock-out must be after clock-in.",
                fields={"clock_out": ["Must be after clock-in."]},
                status=400,
            )
        record.clock_out = now
        record.hours = calc_hours(record.clock_in, now)
        record.save(update_fields=["clock_out", "hours", "updated_at"])
        transition(
            record,
            AttendanceStatus.COMPLETE,
            actor,
            ATTENDANCE_TRANSITIONS,
            ip=ip,
            action="attendance.clock_out",
            extra_changes={"clock_out": now.isoformat(), "hours": str(record.hours)},
        )
    return record


# --- system close + HR correction (BR-24, D-36) ----------------------------------------------------


def close_open_attendance(today: date | None = None) -> int:
    """`manage.py close_open_attendance` (cron): open records of previous days → incomplete."""
    today = today or business_today()
    count = 0
    for record in Attendance.objects.filter(status=AttendanceStatus.OPEN, date__lt=today):
        transition(record, AttendanceStatus.INCOMPLETE, None, ATTENDANCE_TRANSITIONS, action="attendance.incomplete")
        count += 1
    return count


def close_employee_attendance(employee: Employee, actor=None, ip=None) -> int:
    """Offboarding completion (BR-32, D-48): every open record of the employee → incomplete."""
    count = 0
    for record in Attendance.objects.filter(employee=employee, status=AttendanceStatus.OPEN):
        transition(
            record, AttendanceStatus.INCOMPLETE, actor, ATTENDANCE_TRANSITIONS, ip=ip, action="attendance.incomplete"
        )
        count += 1
    return count


def correct(record: Attendance, actor, *, clock_in: datetime, clock_out: datetime, reason: str, ip=None) -> Attendance:
    """HR sets both clock times with a required reason → `corrected`, audited with before/after
    (BR-24). Today's still-open record cannot be corrected (D-36)."""
    if not reason or not reason.strip():
        raise BusinessRuleError(
            "validation_error", "A reason is required.", fields={"reason": ["This field is required."]}, status=400
        )
    if clock_out <= clock_in:
        raise BusinessRuleError(
            "validation_error",
            "Clock-out must be after clock-in.",
            fields={"clock_out": ["Must be after clock-in."]},
            status=400,
        )
    with transaction.atomic():
        record = Attendance.objects.select_for_update().get(pk=record.pk)
        if timezone.localtime(clock_in).date() != record.date:
            raise BusinessRuleError(
                "validation_error",
                "Clock-in must be on the record's date.",
                fields={"clock_in": [f"Must be on {record.date} (Africa/Nairobi)."]},
                status=400,
            )
        if record.status == AttendanceStatus.OPEN:
            if record.date >= business_today():
                raise BusinessRuleError(
                    "invalid_transition", "Today's open record cannot be corrected; the employee can still clock out."
                )
            transition(record, AttendanceStatus.INCOMPLETE, None, ATTENDANCE_TRANSITIONS, action="attendance.incomplete")
        before = {
            "clock_in": record.clock_in.isoformat(),
            "clock_out": record.clock_out.isoformat() if record.clock_out else None,
            "hours": str(record.hours) if record.hours is not None else None,
        }
        record.clock_in = clock_in
        record.clock_out = clock_out
        record.hours = calc_hours(clock_in, clock_out)
        record.correction_reason = reason.strip()
        record.corrected_by = actor
        record.save(update_fields=["clock_in", "clock_out", "hours", "correction_reason", "corrected_by", "updated_at"])
        transition(
            record,
            AttendanceStatus.CORRECTED,
            actor,
            ATTENDANCE_TRANSITIONS,
            ip=ip,
            action="attendance.corrected",
            extra_changes={
                "clock_in": [before["clock_in"], clock_in.isoformat()],
                "clock_out": [before["clock_out"], clock_out.isoformat()],
                "hours": [before["hours"], str(record.hours)],
                "reason": record.correction_reason,
            },
        )
    return record


# --- timesheet (D-37) & payroll helpers (S4) --------------------------------------------------------


def timesheet(employee: Employee, month: date) -> dict:
    """One row per calendar day of `month` plus totals. Day status (D-37): a record → present /
    incomplete; otherwise holiday › weekend › on_leave (approved, working day) › absent (past
    working day); future working days and days outside the employment window (before the hire date,
    after the offboarding last_day, D-52) → null."""
    first, last = month_bounds(month)
    today = business_today()
    _, employed_until = employment_window(employee, first, last)
    weekdays = work_weekdays()
    records = {r.date: r for r in Attendance.objects.filter(employee=employee, date__range=(first, last))}
    holidays = dict(
        PublicHoliday.objects.filter(company_id=employee.company_id, date__range=(first, last)).values_list("date", "name")
    )
    leave_by_day = {}
    approved = LeaveRequest.objects.filter(
        employee=employee, status=LeaveStatus.APPROVED, start_date__lte=last, end_date__gte=first
    ).select_related("leave_type")
    for request in approved:
        for day in iter_days(max(request.start_date, first), min(request.end_date, last)):
            leave_by_day[day] = request.leave_type.name

    rows = []
    total_hours = Decimal("0.00")
    total_overtime = Decimal("0.00")
    leave_days: dict[str, int] = defaultdict(int)
    absent = present = 0
    for day in iter_days(first, last):
        record = records.get(day)
        is_workday = day.weekday() in weekdays and day not in holidays
        status = None
        if record is not None:
            shown = effective_status(record, today)
            status = "incomplete" if shown == AttendanceStatus.INCOMPLETE else "present"
            present += status == "present"
        elif day < employee.hire_date or day > employed_until:
            status = None
        elif day in holidays:
            status = "holiday"
        elif day.weekday() not in weekdays:
            status = "weekend"
        elif day in leave_by_day:
            status = "on_leave"
            leave_days[leave_by_day[day]] += 1
        elif day < today:
            status = "absent"
            absent += 1
        overtime = record_overtime(record) if record is not None else Decimal("0.00")
        if record is not None and record.hours is not None:
            total_hours += record.hours
        total_overtime += overtime
        rows.append(
            {
                "date": day,
                "weekday": WEEKDAY_CODES[day.weekday()],
                "working_day": is_workday,
                "status": status,
                "attendance_id": record.pk if record else None,
                "attendance_status": effective_status(record, today) if record else None,
                "clock_in": record.clock_in if record else None,
                "clock_out": record.clock_out if record else None,
                "hours": record.hours if record else None,
                "overtime": overtime,
                "leave_type": leave_by_day.get(day) if status == "on_leave" else None,
                "holiday": holidays.get(day),
            }
        )
    return {
        "employee": employee.pk,
        "month": first.strftime("%Y-%m"),
        "days": rows,
        "totals": {
            "hours": total_hours,
            "overtime_hours": total_overtime,
            "present_days": present,
            "absent_days": absent,
            "leave_days": dict(sorted(leave_days.items())),
        },
    }


def overtime_hours(employee: Employee, month: date) -> Decimal:
    """Payroll input (SPEC §6): Σ max(0, hours − 8) of the month's complete/corrected days inside
    the employment window [hire_date, employment_end_date] (D-52)."""
    first, last = employment_window(employee, *month_bounds(month))
    records = Attendance.objects.filter(
        employee=employee, date__range=(first, last), status__in=WORKED_STATUSES, hours__isnull=False
    )
    return sum((calc_overtime(r.hours) for r in records), Decimal("0.00"))
