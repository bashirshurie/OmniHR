"""S5-a — reports (X02): BR-35, BR-33, BR-37, D-47; T-36, T-39. Computed live from the DB.
Today = Tue 24 Nov 2026, work week Sat–Thu (D-08). org (leave_helpers): everyone hired 1 Jan 2025,
each in their own department; m1 manages e1, m2 manages e2."""

from datetime import date, datetime, time, timedelta
from decimal import Decimal

import pytest
from django.db.models import Sum
from django.utils import timezone

from apps.accounts.models import Role
from apps.attendance.models import Attendance, AttendanceStatus
from apps.leave import services as leave_services
from apps.offboarding import services as offboarding_services
from apps.offboarding.models import CHECKLIST_KEYS, OffboardingReason
from apps.payroll import services as payroll_services
from apps.payroll.models import PayrollInput
from apps.recruitment.models import Application, ApplicationStatus, JobStatus, OfferStatus

from .factories import ApplicationFactory, CompanyFactory, JobFactory, OfferFactory, default_company
from .leave_helpers import TODAY, client_for, frozen_calendar, hire, org, request_leave  # noqa: F401

pytestmark = pytest.mark.django_db

R = "/api/v1/reports/"
REPORTS = ["summary", "recruitment", "headcount", "leave", "attendance", "payroll"]
ALLOWED = {
    "hr": set(REPORTS),
    "m1": {"summary", "recruitment", "headcount", "leave", "attendance"},
    "payroll": {"summary", "payroll"},
    "e1": set(),
}


def get(org, who, report, **params):
    res = client_for(org[who]).get(f"{R}{report}/", params)
    assert res.status_code == 200, res.content
    return res.data


def work(employee, day, hours):
    start = timezone.make_aware(datetime.combine(day, time(8, 0)))
    Attendance.objects.create(
        company_id=employee.company_id, employee=employee, date=day, clock_in=start,
        clock_out=start + timedelta(hours=float(hours)), hours=Decimal(hours), status=AttendanceStatus.COMPLETE,
    )  # fmt: skip


def approved_period(org, month=date(2026, 11, 1)):
    period = payroll_services.generate_period(default_company(), month, org["payroll"].user)
    payroll_services.submit(period, org["payroll"].user)
    return payroll_services.approve(period, org["hr"].user)


# --- RBAC (D-47, BR-33) ----------------------------------------------------------------------------


@pytest.mark.parametrize("who", list(ALLOWED))
@pytest.mark.parametrize("report", REPORTS)
def test_role_matrix(org, who, report):
    res = client_for(org[who]).get(f"{R}{report}/")
    expected = 200 if report in ALLOWED[who] else 403
    assert res.status_code == expected, (who, report, res.content)
    if expected == 403:
        assert res.json()["error"]["code"] == "forbidden"


@pytest.mark.parametrize("report", REPORTS)
def test_anonymous_is_401(report, db):
    from rest_framework.test import APIClient

    assert APIClient().get(f"{R}{report}/").status_code == 401


def test_invalid_year_is_400(org):
    res = client_for(org["hr"]).get(f"{R}headcount/", {"year": "abc"})
    assert res.status_code == 400
    assert "year" in res.json()["error"]["fields"]


def test_year_defaults_to_the_current_year(org):
    assert get(org, "hr", "summary")["year"] == 2026
    assert get(org, "hr", "headcount", year=2025)["year"] == 2025


# --- T-36: live, no cache (BR-35) ----------------------------------------------------------------


def test_T36_leave_approval_changes_the_summary_immediately(org):
    request = request_leave(org["e1"], org["annual"], date(2026, 12, 1), date(2026, 12, 3))
    before = get(org, "hr", "summary")["leave"]
    assert before["pending_requests"] == 1
    assert before["days_taken"] == "0.0"
    leave_services.approve(request, org["m1"].user)
    after = get(org, "hr", "summary")["leave"]
    assert after["pending_requests"] == 0
    assert after["days_taken"] == "3.0"
    assert get(org, "m1", "summary")["leave"]["days_taken"] == "3.0"  # e1 is m1's team


def test_new_job_changes_the_summary_immediately(org):
    assert get(org, "hr", "summary")["recruitment"]["open_jobs"] == 0
    JobFactory(hiring_manager=org["m1"].user)
    assert get(org, "hr", "summary")["recruitment"]["open_jobs"] == 1
    assert get(org, "m1", "summary")["recruitment"]["open_jobs"] == 1
    assert get(org, "m2", "summary")["recruitment"]["open_jobs"] == 0  # not m2's job


def test_summaries_are_role_specific(org):
    hr, hm, payroll = get(org, "hr", "summary"), get(org, "m1", "summary"), get(org, "payroll", "summary")
    assert hr["role"] == "HR_ADMIN" and hr["employees"]["headcount"] == 6
    assert hm["role"] == "HIRING_MANAGER" and hm["team"]["headcount"] == 1
    assert payroll["role"] == "PAYROLL_OFFICER" and payroll["employees"]["headcount"] == 6
    assert "payroll" not in hm and "recruitment" not in payroll


# --- recruitment ---------------------------------------------------------------------------------


def _applications(job, statuses):
    return [ApplicationFactory(job=job, company=job.company, status=s) for s in statuses]


def test_recruitment_funnel_conversion_and_time_to_hire(org):
    job = JobFactory(hiring_manager=org["m1"].user, title="Backend")
    other = JobFactory(hiring_manager=org["m2"].user, title="Support")
    apps = _applications(
        job,
        [ApplicationStatus.APPLIED, ApplicationStatus.APPLIED, ApplicationStatus.SCREENING, ApplicationStatus.INTERVIEW,
         ApplicationStatus.HIRED, ApplicationStatus.HIRED, ApplicationStatus.REJECTED, ApplicationStatus.WITHDRAWN],
    )  # fmt: skip
    _applications(other, [ApplicationStatus.APPLIED, ApplicationStatus.HIRED])
    applied_on = timezone.make_aware(datetime(2026, 10, 1, 10, 0))
    for app, days in ((apps[4], 10), (apps[5], 20)):
        Application.objects.filter(pk=app.pk).update(created_at=applied_on)
        OfferFactory(application=app, company=app.company, status=OfferStatus.ACCEPTED,
                     responded_at=applied_on + timedelta(days=days))  # fmt: skip

    data = get(org, "hr", "recruitment")
    assert data["totals"]["total"] == 10
    assert data["totals"]["hired"] == 3
    assert data["totals"]["conversion_rate"] == 30.0
    row = next(r for r in data["jobs"] if r["job"] == job.pk)
    assert (row["applied"], row["screening"], row["interview"], row["offered"], row["hired"]) == (2, 1, 1, 0, 2)
    assert (row["rejected"], row["withdrawn"], row["total"]) == (1, 1, 8)
    assert row["conversion_rate"] == 25.0
    assert row["time_to_hire_days"] == 15.0  # median of 10 and 20

    hm = get(org, "m1", "recruitment")
    assert [r["job"] for r in hm["jobs"]] == [job.pk]  # own jobs only
    assert hm["totals"]["total"] == 8
    assert get(org, "hr", "recruitment", job=other.pk)["totals"]["total"] == 2
    assert get(org, "hr", "recruitment", department=job.department_id)["totals"]["total"] == 8
    assert get(org, "hr", "recruitment", year=2025)["totals"]["total"] == 0


# --- headcount -----------------------------------------------------------------------------------


def test_headcount_by_department_status_and_hires_exits(org):
    march = hire(manager=org["m1"], hire_date=date(2026, 3, 5))  # onboarding
    offboarding = offboarding_services.initiate(
        actor=org["hr"].user, employee=org["e2"], last_day=date(2026, 11, 20), reason=OffboardingReason.RESIGNATION
    )
    for key in CHECKLIST_KEYS:
        offboarding_services.complete_item(offboarding, key, org["hr"].user)
    offboarding_services.complete(offboarding, org["hr"].user)

    data = get(org, "hr", "headcount")
    # org members never finished onboarding (hire() leaves the tasks open).
    assert data["by_status"] == {"onboarding": 6, "active": 0, "offboarding": 0, "terminated": 1}
    assert data["headcount"] == 6
    assert len(data["by_department"]) == 6  # every org member has their own department; e2 left
    months = {m["month"]: m for m in data["months"]}
    assert months["2026-03"] == {"month": "2026-03", "hires": 1, "exits": 0}
    assert months["2026-11"]["exits"] == 1
    assert data["totals"] == {"hires": 1, "exits": 1}

    team = get(org, "m1", "headcount")
    assert team["headcount"] == 2  # e1 + the March hire
    assert team["by_status"]["onboarding"] == 2
    assert team["totals"] == {"hires": 1, "exits": 0}
    assert get(org, "hr", "headcount", department=march.department_id)["headcount"] == 1


# --- leave ---------------------------------------------------------------------------------------


def test_leave_days_by_type_and_month(org):
    # Annual Mon 30 Nov → Wed 2 Dec: 3 working days, split 1 (Nov) + 2 (Dec); approved.
    approved = request_leave(org["e1"], org["annual"], date(2026, 11, 30), date(2026, 12, 2))
    leave_services.approve(approved, org["m1"].user)
    request_leave(org["e1"], org["sick"], date(2026, 12, 7), date(2026, 12, 8))  # pending, 2 days
    request_leave(org["e2"], org["annual"], date(2026, 12, 9), date(2026, 12, 10))  # pending, m2's team

    data = get(org, "hr", "leave")
    by_type = {r["name"]: r for r in data["by_type"]}
    assert (by_type["Annual"]["taken"], by_type["Annual"]["pending"]) == ("3.0", "2.0")
    assert (by_type["Sick"]["taken"], by_type["Sick"]["pending"]) == ("0.0", "2.0")
    assert by_type["Unpaid"]["taken"] == "0.0"
    months = {m["month"]: m for m in data["months"]}
    assert months["2026-11"] == {"month": "2026-11", "taken": "1.0", "pending": "0.0"}
    assert months["2026-12"] == {"month": "2026-12", "taken": "2.0", "pending": "4.0"}
    assert data["totals"] == {"taken": "3.0", "pending": "4.0"}

    team = get(org, "m1", "leave")
    assert team["totals"] == {"taken": "3.0", "pending": "2.0"}


# --- attendance ----------------------------------------------------------------------------------


def test_attendance_hours_overtime_and_absent_days(org):
    work(org["e1"], date(2026, 11, 23), "10.00")  # 2 h overtime
    work(org["e1"], date(2026, 11, 22), "7.50")
    data = get(org, "m1", "attendance")  # team = e1 only
    months = {m["month"]: m for m in data["months"]}
    # 1–23 Nov: 23 days minus Fridays 6, 13, 20 = 20 working days; 2 worked → 18 absent.
    assert months["2026-11"] == {"month": "2026-11", "hours": "17.50", "overtime_hours": "2.00", "absent_days": 18}
    assert months["2026-12"] == {"month": "2026-12", "hours": "0.00", "overtime_hours": "0.00", "absent_days": 0}
    assert months["2026-10"]["absent_days"] == 26  # 31 days minus Fridays 2, 9, 16, 23, 30
    assert data["by_department"] == [
        {"department": org["e1"].department.name, **{k: data["totals"][k] for k in ("hours", "overtime_hours", "absent_days")}}
    ]
    assert data["totals"]["overtime_hours"] == "2.00"


def test_attendance_report_stops_at_the_last_day(org):
    offboarding_services.initiate(
        actor=org["hr"].user, employee=org["e1"], last_day=date(2026, 11, 10), reason=OffboardingReason.OTHER
    )
    months = {m["month"]: m for m in get(org, "m1", "attendance")["months"]}
    assert months["2026-11"]["absent_days"] == 9  # 1–10 Nov minus Fri 6


def test_on_leave_days_are_not_absent(org):
    leave = request_leave(org["e1"], org["annual"], date(2026, 11, 16), date(2026, 11, 17), actor=org["hr"].user)
    leave_services.approve(leave, org["m1"].user)
    months = {m["month"]: m for m in get(org, "m1", "attendance")["months"]}
    assert months["2026-11"]["absent_days"] == 18  # 20 working days − 2 on leave


# --- payroll -------------------------------------------------------------------------------------


def test_payroll_report_totals_equal_the_approved_inputs(org):
    period = approved_period(org)
    payroll_services.generate_period(default_company(), date(2026, 12, 1), org["payroll"].user)  # draft: excluded
    sums = PayrollInput.objects.filter(period=period).aggregate(g=Sum("gross"), t=Sum("tax"), n=Sum("net"))

    for who in ("hr", "payroll"):
        data = get(org, who, "payroll")
        assert [m["month"] for m in data["months"]] == ["2026-11"]
        month = data["months"][0]
        assert month["headcount"] == 6
        assert (month["gross"], month["tax"], month["net"]) == (str(sums["g"]), str(sums["t"]), str(sums["n"]))
        assert data["ytd"] == {"months": 1, "gross": str(sums["g"]), "tax": str(sums["t"]), "net": str(sums["n"])}
        assert len(data["employees"]) == 6
        e1 = next(r for r in data["employees"] if r["employee"] == org["e1"].pk)
        item = PayrollInput.objects.get(period=period, employee=org["e1"])
        assert (e1["gross"], e1["tax"], e1["net"], e1["months"]) == (str(item.gross), str(item.tax), str(item.net), 1)
    assert sums["t"] > 0


def test_payroll_ytd_adds_up_two_approved_months(org):
    approved_period(org, date(2026, 10, 1))
    approved_period(org, date(2026, 11, 1))
    data = get(org, "hr", "payroll")
    assert data["ytd"]["months"] == 2
    assert Decimal(data["ytd"]["tax"]) == sum(Decimal(m["tax"]) for m in data["months"])
    assert Decimal(data["ytd"]["net"]) == sum(Decimal(r["net"]) for r in data["employees"])
    assert get(org, "hr", "payroll", year=2025)["months"] == []


# --- tenancy (BR-37, T-39) ---------------------------------------------------------------------


def test_T39_reports_only_count_own_company(org):
    approved_period(org)
    JobFactory(hiring_manager=org["m1"].user)
    horizon = CompanyFactory(slug="horizon", name="Horizon Logistics")
    foreign_hr = hire(Role.HR_ADMIN, company=horizon)
    hire(company=horizon, manager=foreign_hr)
    client = client_for(foreign_hr)
    assert client.get(f"{R}headcount/").data["headcount"] == 2
    assert client.get(f"{R}payroll/").data["months"] == []
    assert client.get(f"{R}recruitment/").data["totals"]["total"] == 0
    assert client.get(f"{R}summary/").data["recruitment"]["open_jobs"] == 0
    assert client.get(f"{R}leave/").data["totals"] == {"taken": "0.0", "pending": "0.0"}
    # A job id of another company filters to nothing (never leaks).
    other_job = JobFactory(hiring_manager=org["m1"].user, status=JobStatus.OPEN)
    assert client.get(f"{R}recruitment/", {"job": other_job.pk}).data["jobs"] == []
