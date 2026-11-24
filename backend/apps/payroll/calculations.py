"""Payroll maths (SPEC §6, BR-27). Pure functions, no database access.

Rates (daily, hourly) are kept at full Decimal precision; every money component is rounded once,
to 2 decimals with ROUND_HALF_UP, and the totals are sums of the rounded components."""

from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
WORK_DAY_HOURS = Decimal("8")
OVERTIME_MULTIPLIER = Decimal("1.5")


class NegativeNetError(ValueError):
    """net = gross − tax − other_deductions would be below zero (SPEC §6: net ≥ 0)."""

    def __init__(self, net: Decimal):
        self.net = net
        super().__init__(f"Net pay would be negative ({net}).")


def money(value) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def _rates(base_salary, working_days) -> tuple[Decimal, Decimal]:
    if working_days <= 0:
        raise ValueError("working_days must be positive.")
    daily = Decimal(base_salary) / Decimal(working_days)
    return daily, daily / WORK_DAY_HOURS


def prorated_base(base_salary, working_days, days_worked) -> Decimal:
    """base_salary × days_worked ÷ working_days, rounded to cents."""
    if not 0 <= days_worked <= working_days:
        raise ValueError("days_worked must be between 0 and working_days.")
    _rates(base_salary, working_days)  # validates working_days
    return money(Decimal(base_salary) * Decimal(days_worked) / Decimal(working_days))


def calculate(
    base_salary,
    working_days: int,
    days_worked: int,
    overtime_hours,
    unpaid_days,
    allowances,
    other_deductions,
    tax_rate,
) -> dict:
    """Every SPEC §6 component for one employee and month. Raises NegativeNetError if net < 0."""
    base_salary = Decimal(base_salary)
    daily, hourly = _rates(base_salary, working_days)
    base_part = prorated_base(base_salary, working_days, days_worked)
    overtime_pay = money(Decimal(overtime_hours) * hourly * OVERTIME_MULTIPLIER)
    unpaid_deduction = money(Decimal(unpaid_days) * daily)
    allowances = money(allowances)
    other_deductions = money(other_deductions)
    gross = base_part - unpaid_deduction + overtime_pay + allowances
    tax = money(gross * Decimal(tax_rate))
    net = gross - tax - other_deductions
    if net < 0:
        raise NegativeNetError(net)
    return {
        "daily_rate": daily.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP),
        "hourly_rate": hourly.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP),
        "prorated_base": base_part,
        "overtime_pay": overtime_pay,
        "unpaid_deduction": unpaid_deduction,
        "allowances": allowances,
        "other_deductions": other_deductions,
        "gross": gross,
        "tax": tax,
        "net": net,
    }
