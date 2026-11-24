"""S3-a — attendance & timesheets (F09): BR-23…BR-25, BR-33, BR-36, BR-37, D-36, D-37; T-22, T-23,
T-39. Today = Tue 24 Nov 2026, work week Sat–Thu (D-08)."""

import io
from datetime import date, datetime, time, timedelta
from decimal import Decimal

import pytest
from django.core.management import call_command
from django.utils import timezone

from apps.accounts.models import Role
from apps.attendance import services
from apps.attendance.calculations import hours, overtime
from apps.attendance.models import Attendance, AttendanceStatus
from apps.audit.models import AuditLog
from apps.employees.models import Employee, EmployeeStatus
from apps.leave import services as leave_services
from apps.leave.models import PublicHoliday

from .factories import CompanyFactory, UserFactory
from .leave_helpers import (
    ATTENDANCE,
    TIMESHEETS,
    TODAY,
    client_for,
    frozen_calendar,  # noqa: F401 (autouse fixture)
    hire,
    leave_types,
    org,  # noqa: F401 (fixture)
    request_leave,
    run_parallel,
)

pytestmark = pytest.mark.django_db
CLOCK_IN = f"{ATTENDANCE}clock-in/"
CLOCK_OUT = f"{ATTENDANCE}clock-out/"


def at(day: date, hour: int, minute: int = 0) -> datetime:
    return timezone.make_aware(datetime.combine(day, time(hour, minute)), timezone.get_current_timezone())


def record(employee, day, start_hour=8, worked=8.0, status=AttendanceStatus.COMPLETE):
    start = at(day, start_hour)
    fields = {"clock_in": start, "status": status}
    if worked is not None:
        end = start + timedelta(hours=worked)
        fields.update(clock_out=end, hours=hours(start, end))
    return Attendance.objects.create(company=employee.company, employee=employee, date=day, **fields)


def correct_url(rec):
    return f"{ATTENDANCE}{rec.pk}/correct/"


# --- calculations (unit) ------------------------------------------------------------------------------


def test_hours_two_decimals_capped_at_16():
    day = date(2026, 11, 2)
    assert hours(at(day, 8), at(day, 16, 30)) == Decimal("8.50")
    assert hours(at(day, 8), at(day, 8, 20)) == Decimal("0.33")
    assert hours(at(day, 6), at(day, 6) + timedelta(hours=20)) == Decimal("16.00")
    assert hours(at(day, 9), at(day, 8)) == Decimal("0.00")


def test_overtime_is_hours_beyond_eight():
    assert overtime(Decimal("10.25")) == Decimal("2.25")
    assert overtime(Decimal("8.00")) == Decimal("0.00")
    assert overtime(Decimal("6.5")) == Decimal("0.00")


# --- clock in / out (BR-23, BR-25) ------------------------------------------------------------------


def test_F09_clock_in_then_out_computes_hours(org):
    client = client_for(org["e1"])
    res = client.post(CLOCK_IN)
    assert res.status_code == 201, res.content
    assert (res.data["date"], res.data["status"], res.data["clock_out"]) == (str(TODAY), "open", None)
    rec = Attendance.objects.get(pk=res.data["id"])
    Attendance.objects.filter(pk=rec.pk).update(clock_in=timezone.now() - timedelta(hours=9, minutes=30))
    res = client.post(CLOCK_OUT)
    assert res.status_code == 200, res.content
    assert (res.data["status"], res.data["hours"], res.data["overtime"]) == ("complete", "9.50", "1.50")
    assert AuditLog.objects.filter(action="attendance.clock_in", entity_id=str(rec.pk)).exists()
    assert AuditLog.objects.get(action="attendance.clock_out", entity_id=str(rec.pk)).changes["hours"] == "9.50"


def test_T22_second_clock_in_is_409(org):
    client = client_for(org["e1"])
    assert client.post(CLOCK_IN).status_code == 201
    res = client.post(CLOCK_IN)
    assert res.status_code == 409
    assert res.data["error"]["code"] == "already_clocked_in"
    client.post(CLOCK_OUT)
    assert client.post(CLOCK_IN).data["error"]["code"] == "already_clocked_in"  # still one per day
    assert Attendance.objects.filter(employee=org["e1"]).count() == 1


def test_clock_out_needs_an_open_record_today(org):
    client = client_for(org["e1"])
    record(org["e1"], TODAY - timedelta(days=1), worked=None, status=AttendanceStatus.OPEN)  # yesterday's
    res = client.post(CLOCK_OUT)
    assert res.status_code == 409
    assert res.data["error"]["code"] == "not_clocked_in"
    client.post(CLOCK_IN)
    assert client.post(CLOCK_OUT).status_code == 200
    assert client.post(CLOCK_OUT).data["error"]["code"] == "already_clocked_out"


def test_T23_clock_in_on_approved_leave_day_is_409(org):
    leave = request_leave(org["e1"], org["annual"], TODAY, TODAY)
    client = client_for(org["e1"])
    assert client.post(CLOCK_IN).status_code == 201  # pending leave does not block
    Attendance.objects.all().delete()
    leave_services.approve(leave, org["m1"].user)
    res = client.post(CLOCK_IN)
    assert res.status_code == 409
    assert res.data["error"]["code"] == "on_leave"
    assert not Attendance.objects.exists()


def test_clock_in_only_for_eligible_employees(org):
    Employee.objects.filter(pk=org["e1"].pk).update(status=EmployeeStatus.TERMINATED)
    res = client_for(org["e1"]).post(CLOCK_IN)
    assert res.status_code == 409
    assert res.data["error"]["code"] == "employee_not_eligible"
    nobody = UserFactory(company=org["hr"].company)  # a user without an Employee record
    assert client_for(nobody).post(CLOCK_IN).status_code == 403


@pytest.mark.django_db(transaction=True)
def test_T22_concurrent_clock_ins_create_one_record(frozen_calendar):
    employee = hire()
    results = run_parallel(lambda: services.clock_in(employee.user), lambda: services.clock_in(employee.user))
    assert sorted(r[0] for r in results) == ["err", "ok"], results
    assert [r[1] for r in results if r[0] == "err"] == ["already_clocked_in"]
    assert Attendance.objects.count() == 1


# --- incomplete & correction (BR-24, D-36) ------------------------------------------------------------


def test_past_open_record_reads_incomplete_and_cron_closes_it(org):
    old = record(org["e1"], TODAY - timedelta(days=1), worked=None, status=AttendanceStatus.OPEN)
    today = record(org["e1"], TODAY, worked=None, status=AttendanceStatus.OPEN)
    client = client_for(org["hr"])
    rows = {row["id"]: row["status"] for row in client.get(ATTENDANCE).data["results"]}
    assert rows == {old.pk: "incomplete", today.pk: "open"}
    assert {r["id"] for r in client.get(ATTENDANCE, {"status": "incomplete"}).data["results"]} == {old.pk}
    assert {r["id"] for r in client.get(ATTENDANCE, {"status": "open"}).data["results"]} == {today.pk}
    out = io.StringIO()
    call_command("close_open_attendance", stdout=out)
    assert "incomplete: 1" in out.getvalue()
    old.refresh_from_db()
    today.refresh_from_db()
    assert (old.status, today.status) == (AttendanceStatus.INCOMPLETE, AttendanceStatus.OPEN)
    assert AuditLog.objects.filter(action="attendance.incomplete", entity_id=str(old.pk), actor=None).exists()


def test_BR24_hr_corrects_with_reason_and_audit(org):
    day = date(2026, 11, 23)
    rec = record(org["e1"], day, worked=None, status=AttendanceStatus.INCOMPLETE)
    body = {"clock_in": at(day, 8).isoformat(), "clock_out": at(day, 18, 15).isoformat(), "reason": "Forgot to clock out"}
    res = client_for(org["hr"]).post(correct_url(rec), body, format="json")
    assert res.status_code == 200, res.content
    assert (res.data["status"], res.data["hours"], res.data["overtime"]) == ("corrected", "10.25", "2.25")
    assert res.data["correction_reason"] == "Forgot to clock out"
    assert res.data["corrected_by"] == org["hr"].user.pk
    entry = AuditLog.objects.get(action="attendance.corrected", entity_id=str(rec.pk))
    assert entry.actor == org["hr"].user
    assert entry.changes["status"] == ["incomplete", "corrected"]
    assert entry.changes["reason"] == "Forgot to clock out"
    assert entry.changes["clock_out"][0] is None and entry.changes["hours"] == [None, "10.25"]
    # A corrected (or complete) day can be corrected again (D-36)
    body["clock_out"] = at(day, 16).isoformat()
    assert client_for(org["hr"]).post(correct_url(rec), body, format="json").data["hours"] == "8.00"


def test_correction_rules(org):
    day = date(2026, 11, 23)
    rec = record(org["e1"], day)
    hr = client_for(org["hr"])
    ok = {"clock_in": at(day, 8).isoformat(), "clock_out": at(day, 9).isoformat(), "reason": "Fix"}
    for bad, field in (
        ({**ok, "reason": "   "}, "reason"),
        ({**ok, "clock_out": at(day, 7).isoformat()}, "clock_out"),
        ({**ok, "clock_in": at(day - timedelta(days=1), 8).isoformat()}, "clock_in"),
    ):
        res = hr.post(correct_url(rec), bad, format="json")
        assert res.status_code == 400, bad
        assert field in res.data["error"]["fields"]
    for role in ("m1", "e1", "payroll"):
        assert client_for(org[role]).post(correct_url(rec), ok, format="json").status_code == 403
    today_open = record(org["e2"], TODAY, worked=None, status=AttendanceStatus.OPEN)
    body = {**ok, "clock_in": at(TODAY, 8).isoformat(), "clock_out": at(TODAY, 9).isoformat()}
    res = hr.post(correct_url(today_open), body, format="json")
    assert res.status_code == 409
    assert res.data["error"]["code"] == "invalid_transition"
    past_open = record(org["e2"], day, worked=None, status=AttendanceStatus.OPEN)
    assert hr.post(correct_url(past_open), ok, format="json").data["status"] == "corrected"


# --- timesheet (D-37) & payroll helper -----------------------------------------------------------------


@pytest.fixture
def november(org):
    """e1 in Nov 2026: holiday Tue 10; approved Annual Sun 15–Mon 16; records Mon 2 (10 h), Tue 3
    (incomplete), Wed 4 (corrected 9 h), Fri 6 (4 h on the weekend) and today (open)."""
    e1 = org["e1"]
    PublicHoliday.objects.create(company=e1.company, date=date(2026, 11, 10), name="Fictional Day")
    leave = request_leave(e1, org["annual"], date(2026, 11, 15), date(2026, 11, 16), actor=org["hr"].user)
    leave_services.approve(leave, org["m1"].user)
    record(e1, date(2026, 11, 2), worked=10)
    record(e1, date(2026, 11, 3), worked=None, status=AttendanceStatus.INCOMPLETE)
    record(e1, date(2026, 11, 4), worked=9, status=AttendanceStatus.CORRECTED)
    record(e1, date(2026, 11, 6), worked=4)
    record(e1, TODAY, worked=None, status=AttendanceStatus.OPEN)
    return org


def test_timesheet_statuses_and_totals(november):
    res = client_for(november["e1"]).get(TIMESHEETS, {"month": "2026-11"})
    assert res.status_code == 200, res.content
    days = {row["date"]: row for row in res.data["days"]}
    assert len(days) == 30
    expected = {
        "2026-11-01": "absent",  # Sunday is a working day (D-08)
        "2026-11-02": "present",
        "2026-11-03": "incomplete",
        "2026-11-04": "present",
        "2026-11-06": "present",  # worked on a Friday
        "2026-11-10": "holiday",
        "2026-11-13": "weekend",
        "2026-11-15": "on_leave",
        "2026-11-16": "on_leave",
        "2026-11-24": "present",  # open today
        "2026-11-25": None,  # future working day
        "2026-11-27": "weekend",
    }
    assert {d: days[d]["status"] for d in expected} == expected
    assert (days["2026-11-02"]["hours"], days["2026-11-02"]["overtime"]) == ("10.00", "2.00")
    assert days["2026-11-06"]["overtime"] == "0.00"
    assert days["2026-11-15"]["leave_type"] == "Annual"
    assert days["2026-11-10"]["holiday"] == "Fictional Day"
    assert days["2026-11-13"]["working_day"] is False
    # 20 working days on 1–23 Nov − holiday − 2 leave − 3 days with records = 14 absent
    assert res.data["totals"] == {
        "hours": "23.00",
        "overtime_hours": "3.00",
        "present_days": 4,
        "absent_days": 14,
        "leave_days": {"Annual": 2},
    }
    assert res.data["employee_name"] == november["e1"].user.full_name


def test_timesheet_days_before_hire_are_null(org):
    newcomer = hire(hire_date=date(2026, 11, 18))
    days = {r["date"]: r["status"] for r in client_for(newcomer).get(TIMESHEETS, {"month": "2026-11"}).data["days"]}
    assert (days["2026-11-17"], days["2026-11-18"], days["2026-11-20"]) == (None, "absent", "weekend")


def test_timesheet_scope_and_validation(november):
    e1 = november["e1"].pk
    assert client_for(november["m1"]).get(TIMESHEETS, {"month": "2026-11", "employee": e1}).status_code == 200
    assert client_for(november["payroll"]).get(TIMESHEETS, {"month": "2026-11", "employee": e1}).status_code == 200
    assert client_for(november["m2"]).get(TIMESHEETS, {"month": "2026-11", "employee": e1}).status_code == 404
    assert client_for(november["e2"]).get(TIMESHEETS, {"month": "2026-11", "employee": e1}).status_code == 404
    for params in ({}, {"month": "2026-13"}, {"month": "11-2026"}):
        res = client_for(november["e1"]).get(TIMESHEETS, params)
        assert res.status_code == 400
        assert "month" in res.data["error"]["fields"]


def test_overtime_hours_helper_counts_complete_and_corrected_days(november):
    assert services.overtime_hours(november["e1"], date(2026, 11, 1)) == Decimal("3.00")
    assert services.overtime_hours(november["e1"], date(2026, 10, 1)) == 0
    assert services.overtime_hours(november["e2"], date(2026, 11, 1)) == 0


# --- scope & tenancy (BR-33, BR-37) ------------------------------------------------------------------


def test_attendance_scope(org):
    mine = record(org["e1"], date(2026, 11, 23))
    other = record(org["e2"], date(2026, 11, 23))
    ids = lambda who, **q: {r["id"] for r in client_for(org[who]).get(ATTENDANCE, q).data["results"]}  # noqa: E731
    assert ids("e1") == {mine.pk}
    assert ids("m1") == {mine.pk}  # team ∪ self
    assert ids("payroll") == ids("hr") == {mine.pk, other.pk}
    assert ids("hr", employee=org["e2"].pk) == {other.pk}
    assert ids("hr", date_from="2026-11-24") == set()
    assert client_for(org["e1"]).get(f"{ATTENDANCE}{other.pk}/").status_code == 404
    assert client_for(org["m1"]).get(f"{ATTENDANCE}{other.pk}/").status_code == 404


def test_T39_other_company_attendance_is_invisible(org):
    rec = record(org["e1"], date(2026, 11, 23))
    horizon = CompanyFactory(slug="horizon-att", name="Horizon")
    leave_types(horizon)
    other_hr = client_for(hire(Role.HR_ADMIN, company=horizon))
    assert other_hr.get(ATTENDANCE).data["count"] == 0
    assert other_hr.get(f"{ATTENDANCE}{rec.pk}/").status_code == 404
    body = {"clock_in": at(rec.date, 8).isoformat(), "clock_out": at(rec.date, 9).isoformat(), "reason": "x"}
    assert other_hr.post(correct_url(rec), body, format="json").status_code == 404
    assert other_hr.get(TIMESHEETS, {"month": "2026-11", "employee": org["e1"].pk}).status_code == 404
