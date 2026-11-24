"""S5-a — offboarding (F12): BR-32, BR-33, BR-36, BR-37, D-48…D-52; T-30, T-31, T-39, T-40.
Today = Tue 24 Nov 2026, work week Sat–Thu (D-08). org (leave_helpers): hr manages m1, m2,
payroll; m1 manages e1; m2 manages e2; everyone hired 1 Jan 2025."""

from datetime import date, datetime, time, timedelta
from decimal import Decimal

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.attendance.models import Attendance, AttendanceStatus
from apps.audit.models import AuditLog
from apps.employees.models import Employee, EmployeeStatus
from apps.leave import services as leave_services
from apps.leave.models import LeaveLedger, LeaveRequest, LeaveStatus, LedgerKind
from apps.offboarding import services
from apps.offboarding.models import CHECKLIST_KEYS, Offboarding, OffboardingReason, OffboardingStatus
from apps.offboarding.selectors import employment_end_date
from apps.payroll import services as payroll_services
from apps.payroll.models import PayrollInput

from .conftest import csrf_headers, login
from .factories import CompanyFactory, default_company
from .leave_helpers import TODAY, balance, client_for, frozen_calendar, hire, org, request_leave  # noqa: F401

pytestmark = pytest.mark.django_db

OFFBOARDINGS = "/api/v1/offboardings/"
REFRESH_URL = "/api/v1/auth/refresh/"
ME_URL = "/api/v1/me/"


def initiate(org, employee_key="e1", last_day=TODAY, actor_key="hr", reason=OffboardingReason.RESIGNATION):
    return services.initiate(
        actor=org[actor_key].user, employee=org[employee_key], last_day=last_day, reason=reason
    )


def tick_all(offboarding, hr_user):
    for key in CHECKLIST_KEYS:
        offboarding = services.complete_item(offboarding, key, hr_user)
    return offboarding


def ready(org, employee_key="e1", last_day=TODAY):
    """An initiated offboarding with every checklist item done."""
    return tick_all(initiate(org, employee_key, last_day), org["hr"].user)


def error(res):
    return res.json()["error"]


def work(employee, day, *, status=AttendanceStatus.COMPLETE, hours="8.00"):
    start = timezone.make_aware(datetime.combine(day, time(8, 0)))
    open_ = status == AttendanceStatus.OPEN
    return Attendance.objects.create(
        company_id=employee.company_id, employee=employee, date=day, clock_in=start,
        clock_out=None if open_ else start + timedelta(hours=float(hours)),
        hours=None if open_ else Decimal(hours), status=status,
    )  # fmt: skip


# --- initiate (D-48) ---------------------------------------------------------------------------


def test_manager_initiates_for_their_team_member(org):
    res = client_for(org["m1"]).post(
        OFFBOARDINGS,
        {"employee": org["e1"].pk, "last_day": "2026-12-15", "reason": "resignation", "notes": "Moving abroad"},
        format="json",
    )
    assert res.status_code == 201, res.content
    assert res.data["status"] == "initiated"
    assert res.data["employee_status"] == "offboarding"
    assert [i["key"] for i in res.data["checklist"]] == list(CHECKLIST_KEYS)
    assert res.data["open_items"] == list(CHECKLIST_KEYS)
    org["e1"].refresh_from_db()
    assert org["e1"].status == EmployeeStatus.OFFBOARDING
    assert AuditLog.objects.filter(action="offboarding.initiated").exists()
    assert AuditLog.objects.filter(action="employee.offboarding", entity_id=str(org["e1"].pk)).exists()


def test_onboarding_employee_can_be_offboarded(org):
    newcomer = hire(manager=org["m1"])
    assert newcomer.status == EmployeeStatus.ONBOARDING
    initiate(org, "e1")  # unrelated
    services.initiate(actor=org["hr"].user, employee=newcomer, last_day=TODAY, reason=OffboardingReason.OTHER)
    newcomer.refresh_from_db()
    assert newcomer.status == EmployeeStatus.OFFBOARDING


def test_manager_cannot_set_a_past_last_day(org):
    res = client_for(org["m1"]).post(
        OFFBOARDINGS, {"employee": org["e1"].pk, "last_day": "2026-11-23", "reason": "resignation"}, format="json"
    )
    assert res.status_code == 400
    assert "last_day" in error(res)["fields"]


def test_hr_may_record_a_past_last_day(org):
    res = client_for(org["hr"]).post(
        OFFBOARDINGS, {"employee": org["e1"].pk, "last_day": "2026-10-31", "reason": "termination"}, format="json"
    )
    assert res.status_code == 201, res.content


def test_last_day_before_hire_date_is_400(org):
    res = client_for(org["hr"]).post(
        OFFBOARDINGS, {"employee": org["e1"].pk, "last_day": "2024-12-31", "reason": "other"}, format="json"
    )
    assert res.status_code == 400
    assert "last_day" in error(res)["fields"]


def test_manager_of_another_team_is_403(org):
    res = client_for(org["m2"]).post(
        OFFBOARDINGS, {"employee": org["e1"].pk, "last_day": "2026-12-15", "reason": "resignation"}, format="json"
    )
    assert res.status_code == 403


@pytest.mark.parametrize("who", ["e2", "payroll"])
def test_employee_and_payroll_cannot_initiate(org, who):
    res = client_for(org[who]).post(
        OFFBOARDINGS, {"employee": org["e1"].pk, "last_day": "2026-12-15", "reason": "resignation"}, format="json"
    )
    assert res.status_code == 403


def test_nobody_offboards_themselves(org):
    res = client_for(org["hr"]).post(
        OFFBOARDINGS, {"employee": org["hr"].pk, "last_day": "2026-12-15", "reason": "resignation"}, format="json"
    )
    assert res.status_code == 403


def test_second_initiate_is_409(org):
    initiate(org)
    res = client_for(org["hr"]).post(
        OFFBOARDINGS, {"employee": org["e1"].pk, "last_day": "2026-12-15", "reason": "resignation"}, format="json"
    )
    assert res.status_code == 409
    assert error(res)["code"] == "invalid_transition"


def test_terminated_employee_without_offboarding_is_not_eligible(org):
    Employee.objects.filter(pk=org["e1"].pk).update(status=EmployeeStatus.TERMINATED)
    res = client_for(org["hr"]).post(
        OFFBOARDINGS, {"employee": org["e1"].pk, "last_day": "2026-12-15", "reason": "other"}, format="json"
    )
    assert res.status_code == 409
    assert error(res)["code"] == "employee_not_eligible"


# --- checklist ---------------------------------------------------------------------------------


def test_hr_ticks_any_item(org):
    offboarding = initiate(org)
    res = client_for(org["hr"]).post(f"{OFFBOARDINGS}{offboarding.pk}/checklist/exit_interview/complete/")
    assert res.status_code == 200, res.content
    item = next(i for i in res.data["checklist"] if i["key"] == "exit_interview")
    assert item["done"] is True
    assert item["done_by"] == org["hr"].user.pk
    assert item["done_at"]
    assert "exit_interview" not in res.data["open_items"]
    assert AuditLog.objects.filter(action="offboarding.item_completed", changes__item="exit_interview").exists()


@pytest.mark.parametrize("key, code", [("handover", 200), ("equipment", 200), ("access", 403), ("final_settlement", 403)])
def test_manager_ticks_only_handover_and_equipment(org, key, code):
    offboarding = initiate(org)
    res = client_for(org["m1"]).post(f"{OFFBOARDINGS}{offboarding.pk}/checklist/{key}/complete/")
    assert res.status_code == code


def test_other_manager_and_employee_cannot_tick(org):
    offboarding = initiate(org)
    assert client_for(org["m2"]).post(f"{OFFBOARDINGS}{offboarding.pk}/checklist/handover/complete/").status_code == 404
    assert client_for(org["e1"]).post(f"{OFFBOARDINGS}{offboarding.pk}/checklist/handover/complete/").status_code == 403


def test_unknown_checklist_item_is_400(org):
    offboarding = initiate(org)
    res = client_for(org["hr"]).post(f"{OFFBOARDINGS}{offboarding.pk}/checklist/party/complete/")
    assert res.status_code == 400


def test_ticking_twice_is_a_no_op(org):
    offboarding = initiate(org)
    services.complete_item(offboarding, "handover", org["m1"].user)
    services.complete_item(offboarding, "handover", org["hr"].user)
    offboarding.refresh_from_db()
    item = next(i for i in offboarding.checklist if i["key"] == "handover")
    assert item["done_by"] == org["m1"].user.pk
    assert AuditLog.objects.filter(action="offboarding.item_completed").count() == 1


# --- complete (BR-32, T-30) ----------------------------------------------------------------------


def test_complete_before_last_day_is_invalid_transition(org):
    offboarding = ready(org, last_day=TODAY + timedelta(days=1))
    res = client_for(org["hr"]).post(f"{OFFBOARDINGS}{offboarding.pk}/complete/")
    assert res.status_code == 409
    assert error(res)["code"] == "invalid_transition"


def test_complete_with_open_checklist_is_checklist_incomplete(org):
    offboarding = initiate(org)
    services.complete_item(offboarding, "handover", org["hr"].user)
    res = client_for(org["hr"]).post(f"{OFFBOARDINGS}{offboarding.pk}/complete/")
    assert res.status_code == 409
    assert error(res)["code"] == "checklist_incomplete"
    assert error(res)["fields"]["checklist"] == ["equipment", "access", "exit_interview", "final_settlement"]
    org["e1"].refresh_from_db()
    assert org["e1"].status == EmployeeStatus.OFFBOARDING


@pytest.mark.parametrize("who", ["m1", "payroll", "e2"])
def test_only_hr_can_complete(org, who):
    offboarding = ready(org)
    res = client_for(org[who]).post(f"{OFFBOARDINGS}{offboarding.pk}/complete/")
    assert res.status_code in (403, 404)
    if who == "m1":
        assert res.status_code == 403  # in scope, wrong role
    offboarding.refresh_from_db()
    assert offboarding.status == OffboardingStatus.INITIATED


def test_T30_complete_terminates_and_locks_the_user_out_but_keeps_records(org):
    e1 = org["e1"]
    browser = APIClient(enforce_csrf_checks=True)
    assert login(browser, e1.user).status_code == 200  # a live session (refresh cookie)
    bearer = APIClient()
    access = login(bearer, e1.user).data["access"]
    bearer.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    assert bearer.get(ME_URL).status_code == 200
    work(e1, date(2026, 11, 23))
    leave = request_leave(e1, org["sick"], date(2026, 11, 17), date(2026, 11, 18), actor=org["hr"].user)

    offboarding = ready(org)
    res = client_for(org["hr"]).post(f"{OFFBOARDINGS}{offboarding.pk}/complete/")
    assert res.status_code == 200, res.content
    assert res.data["status"] == "completed"
    assert res.data["completed_by"] == org["hr"].user.pk
    assert res.data["employee_status"] == "terminated"

    user = User.objects.get(pk=e1.user_id)
    assert user.is_active is False
    assert login(APIClient(), user).status_code == 401
    assert browser.post(REFRESH_URL, **csrf_headers(browser)).status_code == 401
    assert bearer.get(ME_URL).status_code == 401
    # Records are kept: nothing deleted.
    assert Employee.objects.filter(pk=e1.pk, status=EmployeeStatus.TERMINATED).exists()
    assert Attendance.objects.filter(employee=e1).count() == 1
    assert LeaveRequest.objects.filter(pk=leave.pk).exists()
    assert Offboarding.objects.filter(pk=offboarding.pk).exists()
    assert AuditLog.objects.filter(action="user.deactivated", entity_id=str(user.pk)).exists()
    assert AuditLog.objects.filter(action="offboarding.completed").exists()
    assert AuditLog.objects.filter(action="employee.terminated", entity_id=str(e1.pk)).exists()


def test_complete_closes_open_attendance(org):
    record = work(org["e1"], TODAY, status=AttendanceStatus.OPEN)
    services.complete(ready(org), org["hr"].user)
    record.refresh_from_db()
    assert record.status == AttendanceStatus.INCOMPLETE


def test_complete_twice_is_invalid_transition(org):
    offboarding = ready(org)
    services.complete(offboarding, org["hr"].user)
    res = client_for(org["hr"]).post(f"{OFFBOARDINGS}{offboarding.pk}/complete/")
    assert res.status_code == 409
    assert error(res)["code"] == "invalid_transition"


def test_checklist_is_frozen_after_completion(org):
    offboarding = ready(org)
    services.complete(offboarding, org["hr"].user)
    res = client_for(org["hr"]).post(f"{OFFBOARDINGS}{offboarding.pk}/checklist/handover/complete/")
    assert res.status_code == 409


# --- leave settlement on completion (D-51) --------------------------------------------------------


def _approved(org, employee, leave_type, start, end):
    request = request_leave(employee, leave_type, start, end, actor=org["hr"].user)
    return leave_services.approve(request, org["m1"].user)


def test_pending_leave_is_cancelled_and_released(org):
    pending = request_leave(org["e1"], org["annual"], date(2026, 12, 1), date(2026, 12, 3))
    assert balance(org["e1"], org["annual"]).pending == 3
    services.complete(ready(org), org["hr"].user)
    pending.refresh_from_db()
    assert pending.status == LeaveStatus.CANCELLED
    assert balance(org["e1"], org["annual"]).pending == 0
    assert LeaveLedger.objects.filter(request=pending, kind=LedgerKind.RELEASE).exists()


def test_approved_leave_after_last_day_is_cancelled_and_restored(org):
    future = _approved(org, org["e1"], org["annual"], date(2026, 12, 1), date(2026, 12, 3))
    assert balance(org["e1"], org["annual"]).used == 3
    services.complete(ready(org), org["hr"].user)
    future.refresh_from_db()
    assert future.status == LeaveStatus.CANCELLED
    assert balance(org["e1"], org["annual"]).used == 0
    assert LeaveLedger.objects.get(request=future, kind=LedgerKind.RESTORE).days == 3


def test_straddling_approved_leave_is_truncated_and_difference_restored(org):
    # Sun 22 → Sat 28 Nov: 6 working days (Fri 27 excluded); last_day Tue 24 keeps 22–24 = 3.
    straddling = _approved(org, org["e1"], org["annual"], date(2026, 11, 22), date(2026, 11, 28))
    assert straddling.days == 6
    services.complete(ready(org), org["hr"].user)
    straddling.refresh_from_db()
    assert straddling.status == LeaveStatus.APPROVED
    assert (straddling.end_date, straddling.days) == (TODAY, Decimal("3"))
    assert balance(org["e1"], org["annual"]).used == 3
    assert LeaveLedger.objects.get(request=straddling, kind=LedgerKind.RESTORE).days == 3
    log = AuditLog.objects.get(action="leaverequest.truncated", entity_id=str(straddling.pk))
    assert log.changes["end_date"] == ["2026-11-28", "2026-11-24"]
    assert log.changes["days"] == ["6.0", "3"]


def test_straddling_unpaid_leave_is_truncated_without_a_balance(org):
    unpaid = _approved(org, org["e1"], org["unpaid"], date(2026, 11, 22), date(2026, 11, 28))
    services.complete(ready(org), org["hr"].user)
    unpaid.refresh_from_db()
    assert (unpaid.status, unpaid.end_date, unpaid.days) == (LeaveStatus.APPROVED, TODAY, Decimal("3"))
    assert not LeaveLedger.objects.filter(request=unpaid).exists()
    assert AuditLog.objects.filter(action="leaverequest.truncated", entity_id=str(unpaid.pk)).exists()


def test_truncation_to_zero_working_days_cancels_instead(org):
    # last_day Fri 20 Nov (weekend); leave Fri 20 → Mon 23 has 3 working days, none on/before the 20th.
    leave = _approved(org, org["e1"], org["annual"], date(2026, 11, 20), date(2026, 11, 23))
    assert leave.days == 3
    services.complete(ready(org, last_day=date(2026, 11, 20)), org["hr"].user)
    leave.refresh_from_db()
    assert leave.status == LeaveStatus.CANCELLED
    assert leave.end_date == date(2026, 11, 23)
    assert balance(org["e1"], org["annual"]).used == 0


def test_leave_taken_within_employment_is_kept(org):
    past = _approved(org, org["e1"], org["annual"], date(2026, 11, 16), date(2026, 11, 17))
    services.complete(ready(org), org["hr"].user)
    past.refresh_from_db()
    assert (past.status, past.days) == (LeaveStatus.APPROVED, Decimal("2"))
    assert balance(org["e1"], org["annual"]).used == 2


# --- cancel (D-48) --------------------------------------------------------------------------------


def test_cancel_returns_the_employee_to_active(org):
    offboarding = initiate(org)
    res = client_for(org["hr"]).post(f"{OFFBOARDINGS}{offboarding.pk}/cancel/")
    assert res.status_code == 200, res.content
    assert res.data["status"] == "cancelled"
    org["e1"].refresh_from_db()
    assert org["e1"].status == EmployeeStatus.ACTIVE
    assert employment_end_date(org["e1"]) is None


def test_manager_cannot_cancel(org):
    offboarding = initiate(org)
    assert client_for(org["m1"]).post(f"{OFFBOARDINGS}{offboarding.pk}/cancel/").status_code == 403


def test_cancel_after_completion_is_invalid_transition(org):
    offboarding = ready(org)
    services.complete(offboarding, org["hr"].user)
    res = client_for(org["hr"]).post(f"{OFFBOARDINGS}{offboarding.pk}/cancel/")
    assert res.status_code == 409
    org["e1"].refresh_from_db()
    assert org["e1"].status == EmployeeStatus.TERMINATED


def test_reinitiate_after_cancel_reuses_the_record_with_a_fresh_checklist(org):
    offboarding = initiate(org)
    services.complete_item(offboarding, "handover", org["hr"].user)
    services.cancel(offboarding, org["hr"].user)
    again = services.initiate(
        actor=org["m1"].user, employee=org["e1"], last_day=date(2027, 1, 15), reason=OffboardingReason.OTHER
    )
    assert again.pk == offboarding.pk
    assert again.status == OffboardingStatus.INITIATED
    assert again.last_day == date(2027, 1, 15)
    assert again.open_items == list(CHECKLIST_KEYS)


# --- notice period (D-53): an offboarding employee works until last_day -------------------------------

CLOCK_IN = "/api/v1/attendance/clock-in/"
CLOCK_OUT = "/api/v1/attendance/clock-out/"
LEAVE_REQUESTS = "/api/v1/leave-requests/"
LAST_DAY = date(2026, 12, 15)


def on_notice(org):
    """e1 serving notice like the seeded Peter: offboarding, last day Tue 15 Dec 2026."""
    initiate(org, last_day=LAST_DAY)
    org["e1"].refresh_from_db()
    assert org["e1"].status == EmployeeStatus.OFFBOARDING
    return client_for(org["e1"])


def _today(monkeypatch, day):
    from apps.attendance import services as attendance_services

    monkeypatch.setattr(attendance_services, "business_today", lambda: day)


def test_offboarding_employee_clocks_in_and_out_before_last_day(org):
    client = on_notice(org)
    res = client.post(CLOCK_IN)
    assert res.status_code == 201, res.content
    assert client.post(CLOCK_OUT).status_code == 200


def test_offboarding_employee_clocks_in_on_the_last_day(org, monkeypatch):
    client = on_notice(org)
    _today(monkeypatch, LAST_DAY)
    assert client.post(CLOCK_IN).status_code == 201


def test_offboarding_employee_cannot_clock_in_or_out_after_the_last_day(org, monkeypatch):
    client = on_notice(org)
    _today(monkeypatch, LAST_DAY + timedelta(days=1))
    for url in (CLOCK_IN, CLOCK_OUT):
        res = client.post(url)
        assert res.status_code == 409, url
        assert error(res)["code"] == "employee_not_eligible"
        assert "2026-12-15" in error(res)["message"]
    assert not Attendance.objects.filter(employee=org["e1"]).exists()


def test_terminated_employee_cannot_clock_out(org):
    Employee.objects.filter(pk=org["e1"].pk).update(status=EmployeeStatus.TERMINATED)
    res = client_for(org["e1"]).post(CLOCK_OUT)
    assert res.status_code == 409
    assert error(res)["code"] == "employee_not_eligible"


def test_offboarding_leave_ending_after_last_day_is_400(org):
    client = on_notice(org)
    body = {"leave_type": org["annual"].pk, "start_date": "2026-12-14", "end_date": "2026-12-16"}
    res = client.post(LEAVE_REQUESTS, body, format="json")
    assert res.status_code == 400
    assert error(res)["fields"]["end_date"] == ["Leave must end on or before your last day (2026-12-15)."]
    assert not LeaveRequest.objects.filter(employee=org["e1"]).exists()
    preview = client.get(f"{LEAVE_REQUESTS}preview/", body)  # preview agrees with submit (D-39)
    assert preview.status_code == 400
    assert "end_date" in error(preview)["fields"]


@pytest.mark.parametrize("start, end, days", [("2026-12-14", "2026-12-15", "2.0"), ("2026-12-01", "2026-12-02", "2.0")])
def test_offboarding_leave_ending_on_or_before_last_day_is_201(org, start, end, days):
    client = on_notice(org)
    res = client.post(LEAVE_REQUESTS, {"leave_type": org["annual"].pk, "start_date": start, "end_date": end}, format="json")
    assert res.status_code == 201, res.content
    assert res.data["days"] == days


def test_hr_cannot_book_leave_after_the_last_day_either(org):
    on_notice(org)
    res = client_for(org["hr"]).post(
        LEAVE_REQUESTS,
        {"employee": org["e1"].pk, "leave_type": org["annual"].pk, "start_date": "2026-12-16", "end_date": "2026-12-17"},
        format="json",
    )
    assert res.status_code == 400
    assert "end_date" in error(res)["fields"]


# --- payroll (T-31, D-52) ---------------------------------------------------------------------------


def test_employment_end_date_follows_the_offboarding(org):
    assert employment_end_date(org["e1"]) is None
    offboarding = initiate(org, last_day=date(2026, 12, 15))
    assert payroll_services.employment_end_date(org["e1"]) == date(2026, 12, 15)
    services.cancel(offboarding, org["hr"].user)
    assert payroll_services.employment_end_date(org["e1"]) is None


def test_T31_final_month_prorated_and_next_month_excluded(org):
    services.complete(ready(org, last_day=date(2026, 11, 20)), org["hr"].user)
    november = payroll_services.generate_period(default_company(), date(2026, 11, 1), org["payroll"].user)
    item = PayrollInput.objects.get(period=november, employee=org["e1"])
    assert (item.working_days, item.days_worked) == (26, 17)  # 1–20 Nov minus Fridays 6, 13, 20
    assert item.base == Decimal("1000.00")
    december = payroll_services.generate_period(default_company(), date(2026, 12, 1), org["payroll"].user)
    assert not december.inputs.filter(employee=org["e1"]).exists()
    assert december.inputs.filter(employee=org["e2"]).exists()


def test_terminated_employee_without_offboarding_is_never_payable(org):
    Employee.objects.filter(pk=org["e1"].pk).update(status=EmployeeStatus.TERMINATED)
    period = payroll_services.generate_period(default_company(), date(2026, 11, 1), org["payroll"].user)
    assert not period.inputs.filter(employee=org["e1"]).exists()


def test_december_payroll_deducts_only_unpaid_days_up_to_last_day(org):
    """Leaving Tue 15 Dec; unpaid leave Sun 13 → Sun 20 Dec (7 working days, Fri 18 excluded).
    Only 13, 14, 15 fall inside employment; overtime after the 15th is ignored too."""
    # Approved before the offboarding: once offboarding, a request ending after the last day is refused (D-53).
    _approved(org, org["e1"], org["unpaid"], date(2026, 12, 13), date(2026, 12, 20))
    initiate(org, last_day=date(2026, 12, 15))
    work(org["e1"], date(2026, 12, 12), hours="10.00")  # inside: 2 h overtime
    work(org["e1"], date(2026, 12, 16), hours="12.00")  # after last_day: ignored
    assert leave_services.unpaid_leave_days(org["e1"], date(2026, 12, 1)) == 3
    december = payroll_services.generate_period(default_company(), date(2026, 12, 1), org["payroll"].user)
    item = PayrollInput.objects.get(period=december, employee=org["e1"])
    assert item.unpaid_days == 3
    assert item.overtime_hours == Decimal("2.00")
    assert item.days_worked == 13  # 1–15 Dec minus Fridays 4, 11
    # Never more unpaid days than days worked: prorated base already stops on the 15th.
    assert item.unpaid_days <= item.days_worked


def test_unpaid_days_before_hire_are_ignored(org):
    late = hire(manager=org["m1"], hire_date=date(2026, 11, 10))
    leave_services.LeaveRequest.objects.create(
        company_id=late.company_id, employee=late, leave_type=org["unpaid"], start_date=date(2026, 11, 7),
        end_date=date(2026, 11, 11), days=Decimal("4"), status=LeaveStatus.APPROVED,
    )  # fmt: skip
    assert leave_services.unpaid_leave_days(late, date(2026, 11, 1)) == 2  # 10, 11 Nov only


# --- scope & tenancy (BR-33, BR-37, T-39, T-40) ------------------------------------------------------


def _ids(res):
    assert res.status_code == 200, res.content
    return {row["id"] for row in res.data["results"]}


def test_scope_per_role(org):
    o1 = initiate(org, "e1")
    o2 = initiate(org, "e2")
    assert _ids(client_for(org["hr"]).get(OFFBOARDINGS)) == {o1.pk, o2.pk}
    assert _ids(client_for(org["payroll"]).get(OFFBOARDINGS)) == {o1.pk, o2.pk}
    assert _ids(client_for(org["m1"]).get(OFFBOARDINGS)) == {o1.pk}
    assert _ids(client_for(org["e1"]).get(OFFBOARDINGS)) == {o1.pk}
    assert _ids(client_for(org["e2"]).get(OFFBOARDINGS)) == {o2.pk}
    assert client_for(org["m1"]).get(f"{OFFBOARDINGS}{o2.pk}/").status_code == 404
    assert client_for(org["e1"]).get(f"{OFFBOARDINGS}{o2.pk}/").status_code == 404


def test_employee_reads_own_but_cannot_act(org):
    offboarding = initiate(org)
    client = client_for(org["e1"])
    assert client.get(f"{OFFBOARDINGS}{offboarding.pk}/").status_code == 200
    assert client.post(f"{OFFBOARDINGS}{offboarding.pk}/cancel/").status_code == 403


def test_no_update_or_delete(org):
    offboarding = initiate(org)
    client = client_for(org["hr"])
    assert client.patch(f"{OFFBOARDINGS}{offboarding.pk}/", {"notes": "x"}, format="json").status_code == 405
    assert client.delete(f"{OFFBOARDINGS}{offboarding.pk}/").status_code == 405


def test_filters_and_search(org):
    o1 = initiate(org, "e1")
    o2 = initiate(org, "e2")
    services.cancel(o2, org["hr"].user)
    hr = client_for(org["hr"])
    assert _ids(hr.get(OFFBOARDINGS, {"status": "initiated"})) == {o1.pk}
    assert _ids(hr.get(OFFBOARDINGS, {"search": org["e2"].employee_no})) == {o2.pk}


def test_T39_other_company_offboarding_is_404(org):
    offboarding = initiate(org)
    foreign_hr = hire(Role.HR_ADMIN, company=CompanyFactory(slug="horizon", name="Horizon Logistics"))
    client = client_for(foreign_hr)
    assert _ids(client.get(OFFBOARDINGS)) == set()
    for url in ("", "complete/", "cancel/", "checklist/handover/complete/"):
        method = client.get if url == "" else client.post
        assert method(f"{OFFBOARDINGS}{offboarding.pk}/{url}").status_code == 404


def test_T40_cross_tenant_employee_is_400(org):
    stranger = hire(company=CompanyFactory(slug="horizon", name="Horizon Logistics"))
    res = client_for(org["hr"]).post(
        OFFBOARDINGS, {"employee": stranger.pk, "last_day": "2026-12-15", "reason": "other"}, format="json"
    )
    assert res.status_code == 400
    assert "employee" in error(res)["fields"]


# --- seed (S5-a) -----------------------------------------------------------------------------------


def test_seed_reviews_and_offboardings_idempotently():
    import io

    from django.core.management import call_command

    from apps.payroll.models import PayrollPeriod
    from apps.performance.models import Review

    call_command("seed_demo", stdout=io.StringIO())
    statuses = sorted(Review.objects.filter(company__slug="omniteckno", period="2026-H2").values_list("status", flat=True))
    assert statuses == ["acknowledged", "acknowledged", "draft", "submitted"]
    peter = Offboarding.objects.get(employee__user__email="peter@omnihr.demo")
    assert (peter.status, peter.last_day, peter.employee.status) == ("initiated", date(2026, 12, 15), "offboarding")
    assert sorted(peter.open_items) == ["equipment", "exit_interview", "final_settlement"]
    former = Offboarding.objects.get(employee__user__email="samuel.former@omnihr.demo")
    assert (former.status, former.last_day, former.employee.status) == ("completed", date(2026, 9, 30), "terminated")
    assert former.employee.user.is_active is False
    assert not PayrollInput.objects.filter(employee=former.employee).exists()  # not in Oct / Nov
    october = PayrollPeriod.objects.get(company__slug="omniteckno", month=date(2026, 10, 1))
    stamp = october.updated_at

    # A completed demo offboarding is not undone by a re-seed (user stays inactive).
    Employee.objects.filter(pk=peter.employee_id).update(status=EmployeeStatus.TERMINATED)
    call_command("seed_demo", stdout=io.StringIO())
    assert Review.objects.filter(period="2026-H2").count() == 4
    assert Offboarding.objects.count() == 2
    assert User.objects.get(email="peter@omnihr.demo").is_active is False
    october.refresh_from_db()
    assert october.updated_at == stamp
