"""Demo leave data (fictional). Idempotent: existing types, holidays, balances and requests are left
untouched. Requests go through the real services (balance reservation, ledger, approvals), so the
seed obeys BR-17…BR-22 like the API does."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from apps.accounts.models import User
from apps.employees.models import Employee
from apps.recruitment.services import business_today

from . import services
from .models import LeaveRequest, LeaveType, PublicHoliday

# name, annual_days, is_paid, requires_balance (SPEC §6)
LEAVE_TYPES = [
    ("Annual", Decimal("21"), True, True),
    ("Sick", Decimal("10"), True, True),
    ("Unpaid", Decimal("0"), False, False),
]

# The seeded years 2026 and 2027. November and December stay holiday-free (November matches the
# T-24 payroll example). 1 May 2026, 26 Jun 2026 and 1 Jan 2027 fall on a Friday, the weekend under D-08.
HOLIDAY_DATES = [
    ((1, 1), "New Year's Day"),
    ((5, 1), "Labour Day"),
    ((6, 26), "Independence Day"),
    ((7, 1), "Independence & Union Day"),
]
HOLIDAYS = [(date(year, month, day), name) for year in (2026, 2027) for (month, day), name in HOLIDAY_DATES]


@dataclass(frozen=True)
class RequestSpec:
    email: str
    leave_type: str
    start: date
    end: date
    reason: str
    outcome: str = "pending"  # pending | approved | rejected
    decider_email: str | None = None
    note: str = ""


OMNI_REQUESTS = [
    # Pending: one in Daniel's team, one in Mercy's team.
    RequestSpec("employee@omnihr.demo", "Annual", date(2026, 12, 1), date(2026, 12, 3), "Family visit"),
    RequestSpec("peter@omnihr.demo", "Sick", date(2026, 12, 6), date(2026, 12, 7), "Dental surgery"),
    # Approved, in the past (HR entered it afterwards, BR-18).
    RequestSpec("brian@omnihr.demo", "Annual", date(2026, 10, 19), date(2026, 10, 20), "Moving house",
                "approved", "manager@omnihr.demo", "Enjoy the move."),
    # Approved, upcoming: 20–27 Dec = 7 working days (Fri 25 excluded).
    RequestSpec("lucy@omnihr.demo", "Annual", date(2026, 12, 20), date(2026, 12, 27), "Year-end break",
                "approved", "hr@omnihr.demo", "Approved."),
    RequestSpec("amani@omnihr.demo", "Annual", date(2026, 12, 14), date(2026, 12, 16), "Short trip",
                "rejected", "manager2@omnihr.demo", "Peak support week, please pick other dates."),
    # Approved unpaid leave in November: 2 days for the S4 payroll run.
    RequestSpec("amani@omnihr.demo", "Unpaid", date(2026, 11, 9), date(2026, 11, 10), "Personal matters",
                "approved", "manager2@omnihr.demo"),
]  # fmt: skip


def seed_leave_settings(company) -> dict:
    """Leave types and public holidays of one company (before employees, so the hire hook grants)."""
    types = holidays = 0
    for name, annual, paid, needs_balance in LEAVE_TYPES:
        _, created = LeaveType.objects.get_or_create(
            company=company,
            name=name,
            defaults={"annual_days": annual, "is_paid": paid, "requires_balance": needs_balance},
        )
        types += created
    for day, name in HOLIDAYS:
        _, created = PublicHoliday.objects.get_or_create(company=company, date=day, defaults={"name": name})
        holidays += created
    return {"leave_types": types, "holidays": holidays}


def seed_leave_requests(company, hr: User) -> int:
    today = business_today()
    created = 0
    for spec in OMNI_REQUESTS:
        employee = Employee.objects.select_related("user").get(user__email=spec.email)
        leave_type = LeaveType.objects.get(company=company, name=spec.leave_type)
        if LeaveRequest.objects.filter(employee=employee, leave_type=leave_type, start_date=spec.start).exists():
            continue
        # The employee asks for future leave themself; past leave is entered by HR (BR-18).
        actor = employee.user if spec.start >= today else hr
        request = services.create_request(
            actor=actor,
            employee=employee,
            leave_type=leave_type,
            start_date=spec.start,
            end_date=spec.end,
            reason=spec.reason,
        )
        if spec.outcome != "pending":
            decider = User.objects.get(email=spec.decider_email)
            decide = services.approve if spec.outcome == "approved" else services.reject
            decide(request, decider, spec.note)
        created += 1
    return created


def seed_leave(*, omniteckno, horizon, users: dict) -> dict:
    """After the employees exist: backfill this year's balances (D-33, for employees created before
    leave types existed) and the demo requests (OmniTeckno only)."""
    balances = services.grant_leave_year(business_today().year)
    return {"balances": balances, "requests": seed_leave_requests(omniteckno, users["hr"])}
