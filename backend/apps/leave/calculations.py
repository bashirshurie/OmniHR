"""Leave calendar maths (SPEC §6, BR-17). Pure functions, except `working_days`, which only reads
the company's PublicHoliday rows and then delegates to the pure `count_working_days`."""

from collections.abc import Iterable
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

WEEKDAY_CODES = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")  # date.weekday() order


def work_weekdays(work_week: Iterable[str] | None = None) -> frozenset[int]:
    """`WORK_WEEK` codes (default SAT…THU, D-08) → set of date.weekday() numbers."""
    codes = [c.strip().upper() for c in (settings.WORK_WEEK if work_week is None else work_week)]
    unknown = [c for c in codes if c not in WEEKDAY_CODES]
    if unknown or not codes:
        raise ImproperlyConfigured(f"WORK_WEEK has invalid day codes: {unknown or 'empty'}")
    return frozenset(WEEKDAY_CODES.index(c) for c in codes)


def is_working_day(day: date, holidays: Iterable[date] = (), weekdays: frozenset[int] | None = None) -> bool:
    weekdays = work_weekdays() if weekdays is None else weekdays
    return day.weekday() in weekdays and day not in set(holidays)


def iter_days(start: date, end: date):
    day = start
    while day <= end:
        yield day
        day += timedelta(days=1)


def count_working_days(
    start: date, end: date, holidays: Iterable[date] = (), weekdays: frozenset[int] | None = None
) -> int:
    """Dates in [start, end] (inclusive) that are work-week days and not holidays (BR-17)."""
    if end < start:
        return 0
    weekdays = work_weekdays() if weekdays is None else weekdays
    holidays = set(holidays)
    return sum(1 for d in iter_days(start, end) if d.weekday() in weekdays and d not in holidays)


def count_working_days_by_year(
    start: date, end: date, holidays: Iterable[date] = (), weekdays: frozenset[int] | None = None
) -> dict[int, int]:
    """Working days in [start, end] per calendar year, years without one left out, in year order
    (D-54: a request across 31 Dec spends each year's balance separately)."""
    result = {}
    for year in range(start.year, end.year + 1):
        days = count_working_days(max(start, date(year, 1, 1)), min(end, date(year, 12, 31)), holidays, weekdays)
        if days:
            result[year] = days
    return result


def company_holidays(company_id, start: date, end: date) -> set[date]:
    from .models import PublicHoliday

    return set(
        PublicHoliday.objects.filter(company_id=company_id, date__range=(start, end)).values_list("date", flat=True)
    )


def working_days(company, start: date, end: date) -> int:
    """Working days of `company` in [start, end]: WORK_WEEK minus its PublicHoliday rows."""
    company_id = getattr(company, "pk", company)
    return count_working_days(start, end, company_holidays(company_id, start, end))


def working_days_by_year(company, start: date, end: date) -> dict[int, int]:
    """`working_days` split per calendar year (D-54)."""
    company_id = getattr(company, "pk", company)
    return count_working_days_by_year(start, end, company_holidays(company_id, start, end))


def round_half_day(value: Decimal) -> Decimal:
    """Nearest 0.5, halves rounded up (e.g. 1.25 → 1.5, 1.24 → 1.0)."""
    return (Decimal(value) * 2).quantize(Decimal("1"), rounding=ROUND_HALF_UP) / 2


def prorated_entitlement(annual_days, hire_date: date, year: int) -> Decimal:
    """SPEC §6: annual_days × months left in `year` (the hire month included) ÷ 12, to the nearest
    0.5. Hired before `year` → the full annual_days; hired after it → 0."""
    annual = Decimal(annual_days)
    if hire_date.year < year:
        return round_half_day(annual).quantize(Decimal("0.1"))
    if hire_date.year > year:
        return Decimal("0.0")
    months = 12 - hire_date.month + 1
    return round_half_day(annual * months / 12).quantize(Decimal("0.1"))
