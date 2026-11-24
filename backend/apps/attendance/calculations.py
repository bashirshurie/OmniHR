"""Attendance maths (SPEC §6). Pure functions."""

from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings

MAX_HOURS = Decimal("16")
TWO_PLACES = Decimal("0.01")


def hours(clock_in: datetime, clock_out: datetime) -> Decimal:
    """clock_out − clock_in in hours, 2 decimals (ROUND_HALF_UP), capped at 16; never negative."""
    seconds = Decimal((clock_out - clock_in).total_seconds())
    value = (seconds / Decimal(3600)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    return max(Decimal("0.00"), min(value, MAX_HOURS))


def overtime(day_hours: Decimal, day_length=None) -> Decimal:
    """max(0, hours − 8) for one day (8 = WORK_DAY_HOURS, D-08)."""
    length = Decimal(settings.WORK_DAY_HOURS if day_length is None else day_length)
    return max(Decimal("0.00"), Decimal(day_hours) - length).quantize(TWO_PLACES)
