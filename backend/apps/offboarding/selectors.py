"""Reads other apps need (payroll, leave, attendance, reports) without importing the offboarding
services, which themselves use the leave and attendance services."""

from datetime import date

from .models import ENDING_STATUSES, Offboarding


def employment_end_date(employee) -> date | None:
    """D-52: last_day of the employee's initiated or completed offboarding, else None."""
    return (
        Offboarding.objects.filter(employee_id=getattr(employee, "pk", employee), status__in=ENDING_STATUSES)
        .values_list("last_day", flat=True)
        .first()
    )


def employment_window(employee, first: date, last: date) -> tuple[date, date]:
    """[first, last] clipped to [hire_date, employment_end_date] (may come back empty: start > stop)."""
    end = employment_end_date(employee)
    return max(first, employee.hire_date), min(last, end) if end else last
