"""Shared fixtures for the S3-a leave & attendance tests: a frozen business date, the D-08 work
week and an org with leave types and balances created through the real hire hook (D-33)."""

import threading
from datetime import date
from decimal import Decimal

import pytest
from django.db import connection
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.attendance import filters as attendance_filters
from apps.attendance import services as attendance_services
from apps.core.exceptions import BusinessRuleError
from apps.employees import services as employee_services
from apps.leave import services as leave_services
from apps.leave.models import LeaveBalance, LeaveType
from apps.offboarding import services as offboarding_services
from apps.reports import services as report_services
from apps.reports import views as report_views

from .conftest import login
from .factories import DepartmentFactory, UserFactory, default_company

TODAY = date(2026, 11, 24)  # a Tuesday
SAT_THU = ["SAT", "SUN", "MON", "TUE", "WED", "THU"]
LONG_AGO = date(2025, 1, 1)  # hired before 2026 → full entitlement

LEAVE_REQUESTS = "/api/v1/leave-requests/"
LEAVE_TYPES = "/api/v1/leave-types/"
HOLIDAYS = "/api/v1/public-holidays/"
BALANCES = "/api/v1/leave-balances/"
LEDGER = "/api/v1/leave-ledger/"
ATTENDANCE = "/api/v1/attendance/"
TIMESHEETS = "/api/v1/timesheets/"


@pytest.fixture(autouse=True)
def frozen_calendar(monkeypatch, settings):
    """Business today = Tue 24 Nov 2026 and WORK_WEEK = Sat–Thu (D-08), whatever .env says."""
    settings.WORK_WEEK = SAT_THU
    for module in (
        leave_services, attendance_services, attendance_filters, offboarding_services, report_services, report_views
    ):
        monkeypatch.setattr(module, "business_today", lambda: TODAY)
    return TODAY


def leave_types(company=None) -> dict:
    company = company or default_company()
    return {
        "annual": LeaveType.objects.get_or_create(
            company=company, name="Annual", defaults={"annual_days": Decimal("21")}
        )[0],
        "sick": LeaveType.objects.get_or_create(company=company, name="Sick", defaults={"annual_days": Decimal("10")})[0],
        "unpaid": LeaveType.objects.get_or_create(
            company=company, name="Unpaid", defaults={"annual_days": 0, "is_paid": False, "requires_balance": False}
        )[0],
    }


def hire(role=Role.EMPLOYEE, *, company=None, manager=None, hire_date=LONG_AGO):
    company = company or default_company()
    user = UserFactory(company=company, role=role)
    employee, _ = employee_services.create_employee(
        company,
        full_name=user.full_name,
        email=user.email,
        role=role,
        department=DepartmentFactory(company=company),
        job_title="Fictional role",
        manager=manager,
        hire_date=hire_date,
        base_salary=Decimal("1000.00"),
        actor=None,
    )
    return employee


def client_for(employee_or_user, *, real_login=False) -> APIClient:
    """Authenticated client. Scope tests log many users in, which would trip the login throttle,
    so by default the user is forced in (JWT login itself is covered by test_auth); the
    permission classes, password gate included, still run on every request."""
    user = getattr(employee_or_user, "user", employee_or_user)
    client = APIClient()
    if real_login:
        res = login(client, user)
        assert res.status_code == 200, res.content
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['access']}")
    else:
        client.force_authenticate(user)
    return client


@pytest.fixture
def org(db):
    """Leave types first (so hires get balances), then HR, two managers with one report each, payroll."""
    types = leave_types()
    hr = hire(Role.HR_ADMIN)
    m1 = hire(Role.HIRING_MANAGER, manager=hr)
    m2 = hire(Role.HIRING_MANAGER, manager=hr)
    e1 = hire(Role.EMPLOYEE, manager=m1)
    e2 = hire(Role.EMPLOYEE, manager=m2)
    payroll = hire(Role.PAYROLL_OFFICER, manager=hr)
    return {"hr": hr, "m1": m1, "m2": m2, "e1": e1, "e2": e2, "payroll": payroll, **types}


def balance(employee, leave_type, year=2026) -> LeaveBalance:
    return LeaveBalance.objects.get(employee=employee, leave_type=leave_type, year=year)


def request_leave(employee, leave_type, start, end, *, actor=None, reason=""):
    return leave_services.create_request(
        actor=actor or employee.user, employee=employee, leave_type=leave_type, start_date=start, end_date=end, reason=reason
    )


def run_parallel(*fns):
    """Start every fn at the same moment in its own thread (own DB connection). Returns, in order,
    ("ok", result) or ("err", error code)."""
    barrier = threading.Barrier(len(fns))
    results = [None] * len(fns)

    def worker(index, fn):
        try:
            barrier.wait()
            results[index] = ("ok", fn())
        except BusinessRuleError as exc:
            results[index] = ("err", exc.code)
        finally:
            connection.close()

    threads = [threading.Thread(target=worker, args=(i, fn)) for i, fn in enumerate(fns)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    return results
