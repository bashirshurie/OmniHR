"""S3-a — leave (F08): BR-17…BR-22, BR-33, BR-36, BR-37, D-08, D-33…D-35, D-38; T-17…T-21, T-39, T-40.

Calendar used below (Sat–Thu work week, D-08; today = Tue 24 Nov 2026):
Nov 2026 Fridays 6, 13, 20, 27 · Dec 2026: Tue 1, Wed 2, Thu 3, Fri 4, Sat 5, Sun 6, Mon 7 … Fri 11."""

import io
from datetime import date
from decimal import Decimal

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.db import IntegrityError, transaction

from apps.accounts.models import Role
from apps.audit.models import AuditLog
from apps.core.exceptions import BusinessRuleError
from apps.employees.models import Employee, EmployeeStatus
from apps.leave import services
from apps.leave.calculations import (
    count_working_days,
    count_working_days_by_year,
    prorated_entitlement,
    round_half_day,
    work_weekdays,
    working_days,
)
from apps.leave.models import (
    AppendOnlyError,
    LeaveBalance,
    LeaveLedger,
    LeaveRequest,
    LeaveStatus,
    LedgerKind,
    PublicHoliday,
)

from .factories import CompanyFactory, default_company
from .leave_helpers import (
    BALANCES,
    HOLIDAYS,
    LEAVE_REQUESTS,
    LEAVE_TYPES,
    LEDGER,
    SAT_THU,
    TODAY,
    balance,
    client_for,
    frozen_calendar,  # noqa: F401 (autouse fixture)
    hire,
    leave_types,
    org,  # noqa: F401 (fixture)
    request_leave,
    run_parallel,
)

pytestmark = pytest.mark.django_db


def url(obj=None, action=""):
    base = LEAVE_REQUESTS if obj is None else f"{LEAVE_REQUESTS}{obj.pk}/"
    return f"{base}{action}/" if action else base


def post_request(client, leave_type, start, end, **extra):
    body = {"leave_type": leave_type.pk, "start_date": str(start), "end_date": str(end), **extra}
    return client.post(LEAVE_REQUESTS, body, format="json")


def ledger_kinds(request):
    return list(LeaveLedger.objects.filter(request=request).order_by("id").values_list("kind", flat=True))


# --- calculations (unit) -----------------------------------------------------------------------------


def test_D08_november_2026_has_26_working_days_sat_to_thu():
    """D-08 / T-24 input: 30 days − 4 Fridays (6, 13, 20, 27), no holidays."""
    assert count_working_days(date(2026, 11, 1), date(2026, 11, 30), weekdays=work_weekdays(SAT_THU)) == 26


def test_work_week_is_configurable_and_validated():
    assert count_working_days(date(2026, 11, 1), date(2026, 11, 30), weekdays=work_weekdays(["MON", "TUE", "WED", "THU", "FRI"])) == 21  # fmt: skip
    with pytest.raises(ImproperlyConfigured):
        work_weekdays(["MON", "XYZ"])
    with pytest.raises(ImproperlyConfigured):
        work_weekdays([])


def test_default_work_week_setting_is_sat_to_thu():
    """The code default (D-08); a deployment may still override it with WORK_WEEK in .env."""
    from config.settings import base

    assert 'default=["SAT", "SUN", "MON", "TUE", "WED", "THU"]' in open(base.__file__, encoding="utf-8").read()


def test_T17_working_days_exclude_friday_and_holidays():
    company = default_company()
    PublicHoliday.objects.create(company=company, date=date(2026, 12, 1), name="Fictional Day")
    # Thu 26 Nov → Thu 3 Dec: Fri 27 is the weekend, Tue 1 Dec a holiday → 8 dates − 2 = 6
    assert working_days(company, date(2026, 11, 26), date(2026, 12, 3)) == 6
    assert working_days(company, date(2026, 11, 27), date(2026, 11, 27)) == 0  # Friday only
    other = CompanyFactory()
    assert working_days(other, date(2026, 11, 26), date(2026, 12, 3)) == 7  # holidays are per company


@pytest.mark.parametrize(
    "annual, hired, year, expected",
    [
        ("21", date(2025, 6, 1), 2026, "21.0"),  # hired before the year → full
        ("21", date(2026, 1, 15), 2026, "21.0"),  # 12 months
        ("21", date(2026, 4, 28), 2026, "16.0"),  # 9 months → 15.75 → 16.0
        ("21", date(2026, 11, 21), 2026, "3.5"),  # 2 months → 3.5
        ("10", date(2026, 11, 21), 2026, "1.5"),  # 1.67 → 1.5
        ("10", date(2026, 10, 1), 2026, "2.5"),  # 3 months → 2.5
        ("21", date(2027, 1, 1), 2026, "0.0"),  # hired after the year
    ],
)
def test_prorated_entitlement(annual, hired, year, expected):
    assert prorated_entitlement(Decimal(annual), hired, year) == Decimal(expected)


def test_D54_working_days_split_per_calendar_year():
    weekdays = work_weekdays(SAT_THU)
    # Tue 29 Dec 2026 → Mon 4 Jan 2027: 29/30/31 Dec + 2/3/4 Jan (Fri 1 Jan is the weekend)
    assert count_working_days_by_year(date(2026, 12, 29), date(2027, 1, 4), weekdays=weekdays) == {2026: 3, 2027: 3}
    # A year with no working day is left out (Fri 1 Jan is a weekend day, 2 Jan a holiday)
    split = count_working_days_by_year(date(2026, 12, 31), date(2027, 1, 2), {date(2027, 1, 2)}, weekdays)
    assert split == {2026: 1}
    assert count_working_days_by_year(date(2026, 12, 1), date(2026, 12, 3), weekdays=weekdays) == {2026: 3}


def test_round_half_day():
    assert round_half_day(Decimal("1.25")) == Decimal("1.5")
    assert round_half_day(Decimal("1.24")) == Decimal("1.0")
    assert round_half_day(Decimal("1.75")) == Decimal("2.0")


# --- balances on hire (D-33) -------------------------------------------------------------------------


def test_new_hire_gets_prorated_balances_with_grant_ledger_via_hook(org):
    newcomer = hire(hire_date=date(2026, 11, 21))
    annual, sick = balance(newcomer, org["annual"]), balance(newcomer, org["sick"])
    assert (annual.entitled, sick.entitled) == (Decimal("3.5"), Decimal("1.5"))
    assert not LeaveBalance.objects.filter(employee=newcomer, leave_type=org["unpaid"]).exists()
    grants = LeaveLedger.objects.filter(balance__employee=newcomer, kind=LedgerKind.GRANT)
    assert sorted(grants.values_list("days", flat=True)) == [Decimal("1.5"), Decimal("3.5")]
    hook = AuditLog.objects.get(action="employee.on_created", entity_id=str(newcomer.pk))
    assert len(hook.changes["leave_balances"]) == 2


def test_veteran_gets_full_current_year_and_future_hire_gets_hire_year(org):
    assert balance(org["e1"], org["annual"]).entitled == Decimal("21.0")  # hired 2025 → 2026 full
    future = hire(hire_date=date(2027, 2, 10))  # e.g. an offer accepted now, starting next year
    assert set(LeaveBalance.objects.filter(employee=future).values_list("year", flat=True)) == {2027}
    assert balance(future, org["annual"], 2027).entitled == Decimal("19.5")  # 11 months → 19.25 → 19.5


def test_grant_leave_year_command_is_idempotent(org):
    out = io.StringIO()
    call_command("grant_leave_year", "2027", stdout=out)
    assert "created for 2027: 12" in out.getvalue()  # 6 employees × 2 balance types
    call_command("grant_leave_year", "2027", stdout=(out := io.StringIO()))
    assert "created for 2027: 0" in out.getvalue()
    assert LeaveLedger.objects.filter(balance__year=2027, kind=LedgerKind.GRANT).count() == 12


def test_grant_leave_year_skips_terminated_employees(org):
    Employee.objects.filter(pk=org["e2"].pk).update(status=EmployeeStatus.TERMINATED)
    services.grant_leave_year(2027)
    assert not LeaveBalance.objects.filter(employee=org["e2"], year=2027).exists()


# --- create (BR-17, BR-18, BR-19) ---------------------------------------------------------------------


def test_F08_create_three_days_reserves_balance_and_ignores_client_days(org):
    res = post_request(client_for(org["e1"], real_login=True), org["annual"], date(2026, 12, 1), date(2026, 12, 3), days=99)
    assert res.status_code == 201, res.content
    assert (res.data["days"], res.data["status"], res.data["can_cancel"]) == ("3.0", "pending", True)
    bal = balance(org["e1"], org["annual"])
    assert (bal.pending, bal.used, bal.available) == (Decimal("3.0"), 0, Decimal("18.0"))
    leave = LeaveRequest.objects.get(pk=res.data["id"])
    assert ledger_kinds(leave) == [LedgerKind.RESERVE]
    assert AuditLog.objects.filter(action="leaverequest.created", entity_id=str(leave.pk)).exists()


def test_T17_request_days_exclude_weekend_and_holiday(org):
    PublicHoliday.objects.create(company=org["hr"].company, date=date(2026, 12, 2), name="Fictional Day")
    res = post_request(client_for(org["e1"]), org["annual"], date(2026, 12, 1), date(2026, 12, 7))
    assert res.status_code == 201
    assert res.data["days"] == "5.0"  # 1–7 Dec = 7 dates − Fri 4 − holiday 2


def test_preview_returns_days_available_and_enough(org):
    client = client_for(org["e1"])
    params = {"leave_type": org["annual"].pk, "start_date": "2026-12-01", "end_date": "2026-12-07"}
    res = client.get(url(action="preview"), params)
    assert res.status_code == 200, res.content
    assert res.data == {
        "working_days": 6,
        "available": "21.0",
        "enough": True,
        "years": [{"year": 2026, "working_days": 6, "available": "21.0", "enough": True}],
    }
    unpaid = client.get(url(action="preview"), {**params, "leave_type": org["unpaid"].pk})
    assert unpaid.data == {
        "working_days": 6,
        "available": None,
        "enough": True,
        "years": [{"year": 2026, "working_days": 6, "available": None, "enough": True}],
    }
    assert not LeaveRequest.objects.exists()  # preview never writes


def test_preview_not_enough_and_scope(org):
    services.create_request(
        actor=org["e1"].user, employee=org["e1"], leave_type=org["sick"],
        start_date=date(2026, 12, 1), end_date=date(2026, 12, 10),
    )  # fmt: skip  (9 days of 10)
    params = {"leave_type": org["sick"].pk, "start_date": "2026-12-14", "end_date": "2026-12-15"}
    res = client_for(org["e1"]).get(url(action="preview"), params)
    assert (res.data["working_days"], res.data["available"], res.data["enough"]) == (2, "1.0", False)
    assert res.data["years"] == [{"year": 2026, "working_days": 2, "available": "1.0", "enough": False}]
    # HM previews for a team member; another manager's report → 404
    assert client_for(org["m1"]).get(url(action="preview"), {**params, "employee": org["e1"].pk}).status_code == 200
    assert client_for(org["m2"]).get(url(action="preview"), {**params, "employee": org["e1"].pk}).status_code == 404
    assert client_for(org["e1"]).get(url(action="preview"), {"leave_type": org["sick"].pk}).status_code == 400


def test_D54_preview_beyond_next_year_is_the_same_400_as_create(org):
    client = client_for(org["e1"])
    message = ["Leave can only be requested up to the end of 2027."]
    params = {"leave_type": org["annual"].pk, "start_date": "2028-01-03", "end_date": "2028-01-04"}
    res = client.get(url(action="preview"), params)
    assert res.status_code == 400, res.content
    assert res.data["error"]["fields"] == {"start_date": message}
    created = post_request(client, org["annual"], date(2028, 1, 3), date(2028, 1, 4))
    assert created.status_code == 400
    assert created.data["error"]["fields"] == res.data["error"]["fields"]
    across = client.get(url(action="preview"), {**params, "start_date": "2027-12-30", "end_date": "2028-01-03"})
    assert across.status_code == 400
    assert across.data["error"]["fields"] == {"end_date": message}
    backwards = client.get(url(action="preview"), {**params, "start_date": "2026-12-10", "end_date": "2026-12-09"})
    assert backwards.status_code == 400
    assert "end_date" in backwards.data["error"]["fields"]
    assert not LeaveBalance.objects.filter(year=2028).exists()


def test_T18_overlap_with_pending_or_approved_is_409(org):
    client = client_for(org["e1"])
    first = post_request(client, org["annual"], date(2026, 12, 1), date(2026, 12, 3))
    assert first.status_code == 201
    res = post_request(client, org["sick"], date(2026, 12, 3), date(2026, 12, 5))
    assert res.status_code == 409
    assert res.data["error"]["code"] == "leave_overlap"
    services.approve(LeaveRequest.objects.get(pk=first.data["id"]), org["m1"].user)
    assert post_request(client, org["annual"], date(2026, 11, 30), date(2026, 12, 1)).status_code == 409
    # A rejected/cancelled request frees the dates
    other = request_leave(org["e1"], org["annual"], date(2026, 12, 7), date(2026, 12, 8))
    services.cancel(other, org["e1"].user)
    assert post_request(client, org["annual"], date(2026, 12, 7), date(2026, 12, 8)).status_code == 201


def test_T19_request_over_available_is_409_and_balance_unchanged(org):
    client = client_for(org["e1"])
    res = post_request(client, org["sick"], date(2026, 12, 1), date(2026, 12, 14))  # 12 working days > 10
    assert res.status_code == 409
    error = res.data["error"]
    assert error["code"] == "insufficient_balance"
    assert error["message"] == "Requested 12 days from the 2026 balance but only 10 are available."
    assert error["fields"] == {"end_date": ["Exceeds the available 2026 balance."]}
    bal = balance(org["e1"], org["sick"])
    assert (bal.pending, bal.used) == (0, 0)
    assert not LeaveRequest.objects.exists()


def test_T19_year_before_hire_has_no_balance_and_zero_available(org):
    future = hire(hire_date=date(2027, 2, 10))  # onboarding now, starts next year: nothing for 2026
    res = post_request(client_for(future), org["sick"], date(2026, 12, 1), date(2026, 12, 1))
    assert res.status_code == 409
    assert res.data["error"]["message"] == "Requested 1 days from the 2026 balance but only 0 are available."
    assert not LeaveBalance.objects.filter(employee=future, year=2026).exists()


def test_D54_eligible_for_year_needs_hire_on_or_before_and_no_earlier_exit(org):
    assert services.eligible_for_year(org["e1"], 2027)
    assert not services.eligible_for_year(hire(hire_date=date(2027, 2, 10)), 2026)
    Employee.objects.filter(pk=org["e2"].pk).update(status=EmployeeStatus.TERMINATED)
    org["e2"].refresh_from_db()
    assert not services.eligible_for_year(org["e2"], 2026)
    assert services.balance_for(org["e2"], org["annual"], 2027, lock=False) is None
    assert not LeaveBalance.objects.filter(employee=org["e2"], year=2027).exists()


def test_T19_db_check_balance_can_never_go_below_zero(org):
    bal = balance(org["e1"], org["annual"])
    for changes in ({"used": Decimal("22")}, {"pending": Decimal("-1")}, {"used": Decimal("15"), "pending": Decimal("7")}):
        with pytest.raises(IntegrityError), transaction.atomic():
            LeaveBalance.objects.filter(pk=bal.pk).update(**changes)


def test_unpaid_type_skips_balance(org):
    res = post_request(client_for(org["e1"]), org["unpaid"], date(2026, 12, 1), date(2026, 12, 30))
    assert res.status_code == 201, res.content
    leave = LeaveRequest.objects.get(pk=res.data["id"])
    services.approve(leave, org["m1"].user)
    assert ledger_kinds(leave) == []
    assert not LeaveBalance.objects.filter(leave_type=org["unpaid"]).exists()


def test_BR18_validation_errors(org):
    client = client_for(org["e1"])
    cases = [
        ((date(2026, 12, 3), date(2026, 12, 1)), "end_date"),  # end < start
        ((date(2026, 12, 4), date(2026, 12, 4)), "end_date"),  # Friday only: no working day
        ((date(2028, 1, 3), date(2028, 1, 4)), "start_date"),  # D-54: current or next year only
        ((date(2027, 12, 30), date(2028, 1, 3)), "end_date"),
        ((date(2026, 11, 23), date(2026, 11, 24)), "start_date"),  # in the past
    ]
    for (start, end), field in cases:
        res = post_request(client, org["annual"], start, end)
        assert res.status_code == 400, (start, end, res.content)
        assert field in res.data["error"]["fields"]
    assert post_request(client, org["annual"], TODAY, TODAY).status_code == 201  # today is fine


def test_BR18_hr_may_backdate_and_create_for_anyone(org):
    hr = client_for(org["hr"])
    res = post_request(hr, org["annual"], date(2026, 11, 16), date(2026, 11, 17), employee=org["e2"].pk)
    assert res.status_code == 201, res.content
    assert res.data["employee"] == org["e2"].pk
    assert LeaveRequest.objects.get(pk=res.data["id"]).created_by == org["hr"].user


def test_non_hr_cannot_request_for_someone_else(org):
    for actor in ("m1", "payroll", "e2"):
        res = post_request(client_for(org[actor]), org["annual"], date(2026, 12, 1), date(2026, 12, 1), employee=org["e1"].pk)
        assert res.status_code == 403, actor
        assert res.data["error"]["code"] == "forbidden"


def test_terminated_employees_cannot_request(org):
    """Onboarding, active and offboarding (D-53, see test_offboarding) may request; terminated not."""
    Employee.objects.filter(pk=org["e1"].pk).update(status=EmployeeStatus.TERMINATED)
    res = post_request(client_for(org["e1"]), org["annual"], date(2026, 12, 1), date(2026, 12, 1))
    assert res.status_code == 409
    assert res.data["error"]["code"] == "employee_not_eligible"


# --- approve / reject / cancel (BR-19…BR-22, D-38) ---------------------------------------------------


def test_F08_manager_approves_balance_minus_three_with_ledger(org):
    leave = request_leave(org["e1"], org["annual"], date(2026, 12, 1), date(2026, 12, 3))
    res = client_for(org["m1"]).post(url(leave, "approve"), {"decision_note": "Enjoy"}, format="json")
    assert res.status_code == 200, res.content
    assert (res.data["status"], res.data["decision_note"], res.data["decided_by"]) == ("approved", "Enjoy", org["m1"].user.pk)
    bal = balance(org["e1"], org["annual"])
    assert (bal.used, bal.pending, bal.available) == (Decimal("3.0"), 0, Decimal("18.0"))
    assert ledger_kinds(leave) == [LedgerKind.RESERVE, LedgerKind.RELEASE, LedgerKind.DEDUCT]
    entry = AuditLog.objects.get(action="leaverequest.approved", entity_id=str(leave.pk))
    assert entry.changes["status"] == ["pending", "approved"]
    assert entry.actor == org["m1"].user


def test_hr_approves_anyone_but_payroll_and_employees_cannot(org):
    leave = request_leave(org["e1"], org["annual"], date(2026, 12, 1), date(2026, 12, 1))
    assert client_for(org["payroll"]).post(url(leave, "approve")).status_code == 403  # reads all, never decides
    assert client_for(org["e2"]).post(url(leave, "approve")).status_code == 404  # out of scope
    assert client_for(org["m2"]).post(url(leave, "approve")).status_code == 404  # not their team (BR-33)
    assert client_for(org["hr"]).post(url(leave, "approve")).status_code == 200


def test_T21_self_approval_is_403(org):
    for who, day in (("m1", date(2026, 12, 1)), ("hr", date(2026, 12, 7))):
        leave = request_leave(org[who], org["annual"], day, day)
        for action in ("approve", "reject"):
            res = client_for(org[who]).post(url(leave, action))
            assert res.status_code == 403, (who, action)
            assert res.data["error"]["code"] == "forbidden"
        assert LeaveRequest.objects.get(pk=leave.pk).status == LeaveStatus.PENDING
    # HR has no manager here, so only another HR Admin can approve their leave (D-38).
    other_hr = hire(Role.HR_ADMIN)
    own = LeaveRequest.objects.get(employee=org["hr"])
    assert client_for(other_hr).post(url(own, "approve")).status_code == 200


def test_reject_releases_reservation(org):
    leave = request_leave(org["e1"], org["annual"], date(2026, 12, 1), date(2026, 12, 3))
    res = client_for(org["m1"]).post(url(leave, "reject"), {"decision_note": "Busy week"}, format="json")
    assert res.status_code == 200
    assert res.data["status"] == "rejected"
    bal = balance(org["e1"], org["annual"])
    assert (bal.pending, bal.used) == (0, 0)
    assert ledger_kinds(leave) == [LedgerKind.RESERVE, LedgerKind.RELEASE]
    assert client_for(org["m1"]).post(url(leave, "approve")).data["error"]["code"] == "invalid_transition"


def test_cancel_pending_by_owner_releases(org):
    leave = request_leave(org["e1"], org["annual"], date(2026, 12, 1), date(2026, 12, 3))
    assert client_for(org["m1"]).post(url(leave, "cancel")).status_code == 403  # manager may not cancel
    res = client_for(org["e1"]).post(url(leave, "cancel"))
    assert res.status_code == 200
    assert res.data["status"] == "cancelled"
    assert balance(org["e1"], org["annual"]).pending == 0
    assert ledger_kinds(leave) == [LedgerKind.RESERVE, LedgerKind.RELEASE]


def test_T21_cancel_approved_future_restores_days_with_ledger(org):
    leave = request_leave(org["e1"], org["annual"], date(2026, 12, 1), date(2026, 12, 3))
    services.approve(leave, org["m1"].user)
    res = client_for(org["e1"]).post(url(leave, "cancel"))
    assert res.status_code == 200, res.content
    bal = balance(org["e1"], org["annual"])
    assert (bal.used, bal.pending, bal.available) == (0, 0, Decimal("21.0"))
    assert ledger_kinds(leave) == [LedgerKind.RESERVE, LedgerKind.RELEASE, LedgerKind.DEDUCT, LedgerKind.RESTORE]
    assert AuditLog.objects.filter(action="leaverequest.cancelled", entity_id=str(leave.pk)).exists()


def test_BR21_cancel_approved_already_started_is_409(org):
    for start in (date(2026, 11, 22), TODAY):  # started in the past / starts today
        leave = request_leave(org["e1"], org["annual"], start, start, actor=org["hr"].user)
        services.approve(leave, org["m1"].user)
        res = client_for(org["hr"]).post(url(leave, "cancel"))
        assert res.status_code == 409
        assert res.data["error"]["code"] == "invalid_transition"
    assert balance(org["e1"], org["annual"]).used == Decimal("2.0")


# --- D-54: lazy grant and requests across 31 Dec ----------------------------------------------------


def _drop_next_year_balances():
    assert not LeaveBalance.objects.filter(year=2027).exists()  # nobody ran grant_leave_year


def test_D54_next_year_request_without_balance_grants_it_on_demand(org):
    _drop_next_year_balances()
    res = post_request(client_for(org["e1"]), org["annual"], date(2027, 1, 5), date(2027, 1, 7))
    assert res.status_code == 201, res.content
    bal = balance(org["e1"], org["annual"], 2027)
    assert (bal.entitled, bal.pending, bal.used) == (Decimal("21.0"), Decimal("3.0"), 0)  # hired 2025: full
    grant = LeaveLedger.objects.get(balance=bal, kind=LedgerKind.GRANT)
    assert (grant.days, grant.actor, grant.request) == (Decimal("21.0"), None, None)
    assert ledger_kinds(LeaveRequest.objects.get(pk=res.data["id"])) == [LedgerKind.RESERVE]
    entry = AuditLog.objects.get(action="leavebalance.granted", entity_id=str(bal.pk))
    assert entry.actor is None  # system action
    assert (entry.changes["year"], entry.changes["entitled"], entry.changes["source"]) == (2027, "21.0", "on_demand")
    # Only the type asked for is granted; Sick 2027 still waits for its first use (or the command).
    assert not LeaveBalance.objects.filter(employee=org["e1"], leave_type=org["sick"], year=2027).exists()


def test_D54_lazy_grant_prorates_only_in_the_hire_year(org):
    newcomer = hire(hire_date=date(2026, 7, 1))  # hook: 2026 prorated (6 months → 10.5)
    assert balance(newcomer, org["annual"]).entitled == Decimal("10.5")
    request_leave(newcomer, org["annual"], date(2027, 1, 5), date(2027, 1, 5))
    assert balance(newcomer, org["annual"], 2027).entitled == Decimal("21.0")
    # Hired this year after a balance was removed: re-granted prorated, like the hook.
    LeaveLedger.objects.filter(balance__employee=newcomer, balance__leave_type=org["sick"]).delete()
    LeaveBalance.objects.filter(employee=newcomer, leave_type=org["sick"], year=2026).delete()
    request_leave(newcomer, org["sick"], date(2026, 12, 1), date(2026, 12, 1))
    assert balance(newcomer, org["sick"]).entitled == Decimal("5.0")


def test_D54_preview_grants_once_and_shows_next_year_balance(org):
    _drop_next_year_balances()
    client = client_for(org["e1"])
    params = {"leave_type": org["annual"].pk, "start_date": "2027-01-05", "end_date": "2027-01-07"}
    for _ in range(2):
        res = client.get(url(action="preview"), params)
        assert res.status_code == 200, res.content
        assert res.data["years"] == [{"year": 2027, "working_days": 3, "available": "21.0", "enough": True}]
    assert LeaveBalance.objects.filter(employee=org["e1"], year=2027).count() == 1
    assert AuditLog.objects.filter(action="leavebalance.granted").count() == 1
    assert not LeaveRequest.objects.exists()


def test_D54_cross_year_request_reserves_both_years_and_approve_then_cancel_restores_both(org):
    # Tue 29 Dec 2026 → Mon 4 Jan 2027: 3 working days in each year
    client = client_for(org["e1"])
    params = {"leave_type": org["annual"].pk, "start_date": "2026-12-29", "end_date": "2027-01-04"}
    res = client.get(url(action="preview"), params)
    assert res.status_code == 200, res.content
    assert (res.data["working_days"], res.data["available"], res.data["enough"]) == (6, "42.0", True)
    assert res.data["years"] == [
        {"year": 2026, "working_days": 3, "available": "21.0", "enough": True},
        {"year": 2027, "working_days": 3, "available": "21.0", "enough": True},
    ]

    created = post_request(client, org["annual"], date(2026, 12, 29), date(2027, 1, 4))
    assert created.status_code == 201, created.content
    assert created.data["days"] == "6.0"
    leave = LeaveRequest.objects.get(pk=created.data["id"])
    for year in (2026, 2027):
        bal = balance(org["e1"], org["annual"], year)
        assert (bal.pending, bal.used) == (Decimal("3.0"), 0), year
    reserves = LeaveLedger.objects.filter(request=leave, kind=LedgerKind.RESERVE)
    assert sorted(reserves.values_list("balance__year", "days")) == [(2026, Decimal("3.0")), (2027, Decimal("3.0"))]

    services.approve(leave, org["m1"].user)
    for year in (2026, 2027):
        bal = balance(org["e1"], org["annual"], year)
        assert (bal.pending, bal.used, bal.available) == (0, Decimal("3.0"), Decimal("18.0")), year

    assert client.post(url(leave, "cancel")).status_code == 200
    for year in (2026, 2027):
        bal = balance(org["e1"], org["annual"], year)
        assert (bal.pending, bal.used, bal.available) == (0, 0, Decimal("21.0")), year
        kinds = list(LeaveLedger.objects.filter(request=leave, balance=bal).order_by("id").values_list("kind", flat=True))
        assert kinds == [LedgerKind.RESERVE, LedgerKind.RELEASE, LedgerKind.DEDUCT, LedgerKind.RESTORE], year


def test_D54_cross_year_pending_reject_and_cancel_release_both_years(org):
    for action, actor in (("reject", org["m1"]), ("cancel", org["e1"])):
        leave = request_leave(org["e1"], org["annual"], date(2026, 12, 29), date(2027, 1, 4))
        assert client_for(actor).post(url(leave, action)).status_code == 200, action
        for year in (2026, 2027):
            bal = balance(org["e1"], org["annual"], year)
            assert (bal.pending, bal.used) == (0, 0), (action, year)
        releases = LeaveLedger.objects.filter(request=leave, kind=LedgerKind.RELEASE)
        assert sorted(releases.values_list("balance__year", flat=True)) == [2026, 2027]


def test_D54_cross_year_insufficient_in_either_year_is_409_naming_it(org):
    client = client_for(org["e1"])
    services.balance_for(org["e1"], org["annual"], 2027, lock=False)  # granted (21)
    LeaveBalance.objects.filter(employee=org["e1"], leave_type=org["annual"], year=2027).update(entitled=2)
    res = post_request(client, org["annual"], date(2026, 12, 29), date(2027, 1, 4))
    assert res.status_code == 409, res.content
    assert res.data["error"]["code"] == "insufficient_balance"
    assert res.data["error"]["message"] == "Requested 3 days from the 2027 balance but only 2 are available."
    assert res.data["error"]["fields"] == {"end_date": ["Exceeds the available 2027 balance."]}
    preview = client.get(url(action="preview"), {"leave_type": org["annual"].pk, "start_date": "2026-12-29", "end_date": "2027-01-04"})
    assert preview.data["enough"] is False
    assert [row["enough"] for row in preview.data["years"]] == [True, False]

    LeaveBalance.objects.filter(employee=org["e1"], leave_type=org["annual"], year=2027).update(entitled=21)
    LeaveBalance.objects.filter(employee=org["e1"], leave_type=org["annual"], year=2026).update(entitled=1)
    res = post_request(client, org["annual"], date(2026, 12, 29), date(2027, 1, 4))
    assert res.status_code == 409
    assert res.data["error"]["message"] == "Requested 3 days from the 2026 balance but only 1 are available."
    # Nothing was reserved in either year
    assert not LeaveRequest.objects.exists()
    assert not LeaveLedger.objects.filter(kind=LedgerKind.RESERVE).exists()
    assert LeaveBalance.objects.filter(employee=org["e1"], pending__gt=0).count() == 0


def test_ledger_is_append_only(org):
    entry = LeaveLedger.objects.first()
    entry.note = "edited"
    with pytest.raises(AppendOnlyError):
        entry.save()
    with pytest.raises(AppendOnlyError):
        entry.delete()


# --- T-20 concurrency (BR-19) ------------------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_T20_two_concurrent_approvals_exceeding_balance_exactly_one_succeeds(frozen_calendar):
    """Two pending 3-day requests, entitled 5. Through the API the second could never be submitted
    (submit reserves the days), so B is inserted without a reservation — the state left behind e.g.
    by an admin import. Without the balance row lock both approvals would read the same balance and
    both pass (lost update); with it exactly one wins and the balance stays within the entitlement."""
    types = leave_types()
    manager = hire(Role.HIRING_MANAGER)
    employee = hire(manager=manager)
    LeaveBalance.objects.filter(employee=employee, leave_type=types["annual"]).update(entitled=5)
    a = request_leave(employee, types["annual"], date(2026, 12, 1), date(2026, 12, 3))
    b = LeaveRequest.objects.create(
        company=employee.company, employee=employee, leave_type=types["annual"],
        start_date=date(2026, 12, 7), end_date=date(2026, 12, 9), days=3,
    )  # fmt: skip
    hr = hire(Role.HR_ADMIN)

    results = run_parallel(lambda: services.approve(a, manager.user), lambda: services.approve(b, hr.user))

    assert sorted(r[0] for r in results) == ["err", "ok"], results
    assert [r[1] for r in results if r[0] == "err"] == ["insufficient_balance"]
    bal = balance(employee, types["annual"])
    assert bal.used == 3 and bal.used + bal.pending <= bal.entitled
    assert LeaveRequest.objects.filter(status=LeaveStatus.APPROVED).count() == 1
    assert LeaveLedger.objects.filter(kind=LedgerKind.DEDUCT).count() == 1


@pytest.mark.django_db(transaction=True)
def test_T20_same_request_approved_twice_at_once_counts_once(frozen_calendar):
    types = leave_types()
    manager = hire(Role.HIRING_MANAGER)
    employee = hire(manager=manager)
    hr = hire(Role.HR_ADMIN)
    leave = request_leave(employee, types["annual"], date(2026, 12, 1), date(2026, 12, 3))

    results = run_parallel(lambda: services.approve(leave, manager.user), lambda: services.approve(leave, hr.user))

    assert sorted(r[0] for r in results) == ["err", "ok"], results
    assert [r[1] for r in results if r[0] == "err"] == ["invalid_transition"]
    bal = balance(employee, types["annual"])
    assert (bal.used, bal.pending) == (Decimal("3.0"), 0)
    assert LeaveLedger.objects.filter(kind=LedgerKind.DEDUCT).count() == 1


@pytest.mark.django_db(transaction=True)
def test_T20_two_concurrent_submits_exceeding_balance_exactly_one_succeeds(frozen_calendar):
    types = leave_types()
    employee = hire()
    LeaveBalance.objects.filter(employee=employee, leave_type=types["sick"]).update(entitled=5)
    hr = hire(Role.HR_ADMIN)

    results = run_parallel(
        lambda: request_leave(employee, types["sick"], date(2026, 12, 1), date(2026, 12, 3)),
        lambda: request_leave(employee, types["sick"], date(2026, 12, 7), date(2026, 12, 9), actor=hr.user),
    )

    assert sorted(r[0] for r in results) == ["err", "ok"], results
    assert [r[1] for r in results if r[0] == "err"] == ["insufficient_balance"]
    assert balance(employee, types["sick"]).pending == Decimal("3.0")
    assert LeaveRequest.objects.count() == 1


@pytest.mark.django_db(transaction=True)
def test_D54_concurrent_first_requests_create_one_balance_row(frozen_calendar):
    """Nobody ran grant_leave_year 2027: two submits and a preview of next-year leave arrive at
    once. Exactly one 2027 balance (one grant) is created and both reservations land on it."""
    types = leave_types()
    employee = hire()
    hr = hire(Role.HR_ADMIN)
    assert not LeaveBalance.objects.filter(year=2027).exists()

    results = run_parallel(
        lambda: request_leave(employee, types["annual"], date(2027, 1, 5), date(2027, 1, 7)),
        lambda: request_leave(employee, types["annual"], date(2027, 1, 10), date(2027, 1, 12), actor=hr.user),
        lambda: services.preview(employee, types["annual"], date(2027, 2, 1), date(2027, 2, 2)),
    )

    assert [r[0] for r in results] == ["ok", "ok", "ok"], results
    balances = LeaveBalance.objects.filter(employee=employee, leave_type=types["annual"], year=2027)
    assert balances.count() == 1
    assert (balances[0].entitled, balances[0].pending) == (Decimal("21.0"), Decimal("6.0"))
    assert LeaveLedger.objects.filter(balance__year=2027, kind=LedgerKind.GRANT).count() == 1
    assert AuditLog.objects.filter(action="leavebalance.granted").count() == 1


# --- scope & RBAC (BR-33, D-32) ----------------------------------------------------------------------


def _ids(res):
    assert res.status_code == 200, res.content
    return {row["id"] for row in res.data["results"]}


def test_scope_lists_self_team_and_all(org):
    reqs = {
        key: request_leave(org[key], org["annual"], date(2026, 12, 1), date(2026, 12, 1))
        for key in ("e1", "e2", "m1", "m2", "payroll")
    }
    ids = {k: v.pk for k, v in reqs.items()}
    assert _ids(client_for(org["e1"]).get(LEAVE_REQUESTS)) == {ids["e1"]}
    assert _ids(client_for(org["m1"]).get(LEAVE_REQUESTS)) == {ids["e1"], ids["m1"]}
    assert _ids(client_for(org["payroll"]).get(LEAVE_REQUESTS)) == set(ids.values())
    assert _ids(client_for(org["hr"]).get(LEAVE_REQUESTS)) == set(ids.values())
    # Out of scope → 404 (employee → colleague, manager → other team)
    assert client_for(org["e1"]).get(url(reqs["e2"])).status_code == 404
    assert client_for(org["m1"]).get(url(reqs["e2"])).status_code == 404
    assert client_for(org["e1"]).post(url(reqs["e2"], "cancel")).status_code == 404
    # can_decide tells the UI who may approve
    row = client_for(org["m1"]).get(url(reqs["e1"])).data
    assert (row["can_decide"], row["can_cancel"]) == (True, False)
    assert client_for(org["m1"]).get(url(reqs["m1"])).data["can_decide"] is False


def test_pending_count_and_filters(org):
    a = request_leave(org["e1"], org["annual"], date(2026, 12, 1), date(2026, 12, 1))
    b = request_leave(org["e2"], org["sick"], date(2026, 12, 14), date(2026, 12, 15))
    services.approve(b, org["m2"].user)
    hr = client_for(org["hr"])
    assert hr.get(LEAVE_REQUESTS, {"status": "pending"}).data["count"] == 1
    assert _ids(hr.get(LEAVE_REQUESTS, {"status": ["pending", "approved"]})) == {a.pk, b.pk}
    assert _ids(hr.get(LEAVE_REQUESTS, {"employee": org["e2"].pk})) == {b.pk}
    assert _ids(hr.get(LEAVE_REQUESTS, {"leave_type": org["annual"].pk})) == {a.pk}
    assert _ids(hr.get(LEAVE_REQUESTS, {"date_from": "2026-12-10", "date_to": "2026-12-31"})) == {b.pk}
    assert client_for(org["m1"]).get(LEAVE_REQUESTS, {"status": "pending"}).data["count"] == 1


def test_D39_exclude_self_drops_only_the_callers_requests_with_server_pagination(org):
    reqs = {
        key: request_leave(org[key], org["annual"], date(2026, 12, 1), date(2026, 12, 1))
        for key in ("hr", "m1", "e1", "e2")
    }
    ids = {k: v.pk for k, v in reqs.items()}
    pending = {"status": "pending", "exclude_self": "true"}
    hr = client_for(org["hr"])
    assert _ids(hr.get(LEAVE_REQUESTS, pending)) == {ids["m1"], ids["e1"], ids["e2"]}
    page = hr.get(LEAVE_REQUESTS, {**pending, "page_size": 2}).data
    assert (page["count"], len(page["results"]), page["next"] is not None) == (3, 2, True)
    assert _ids(hr.get(LEAVE_REQUESTS, {"status": "pending", "exclude_self": "false"})) == set(ids.values())
    # HM: team only, own request gone; employee: nothing left
    assert _ids(client_for(org["m1"]).get(LEAVE_REQUESTS, pending)) == {ids["e1"]}
    assert client_for(org["e1"]).get(LEAVE_REQUESTS, pending).data["count"] == 0
    # Every row left is one the caller may decide
    assert all(row["can_decide"] for row in hr.get(LEAVE_REQUESTS, pending).data["results"])


def test_balances_and_ledger_are_scoped(org):
    request_leave(org["e1"], org["annual"], date(2026, 12, 1), date(2026, 12, 1))
    own = client_for(org["e1"]).get(BALANCES).data
    assert {row["employee"] for row in own["results"]} == {org["e1"].pk}
    annual = next(row for row in own["results"] if row["leave_type"] == org["annual"].pk)
    assert (annual["entitled"], annual["pending"], annual["available"]) == ("21.0", "1.0", "20.0")
    assert {row["employee"] for row in client_for(org["m1"]).get(BALANCES).data["results"]} == {org["e1"].pk, org["m1"].pk}
    assert client_for(org["payroll"]).get(BALANCES).data["count"] == 12
    ledger = client_for(org["e1"]).get(LEDGER).data
    assert {row["employee"] for row in ledger["results"]} == {org["e1"].pk}
    assert {row["kind"] for row in ledger["results"]} == {"grant", "reserve"}
    other = LeaveBalance.objects.filter(employee=org["e2"]).first()
    assert client_for(org["e1"]).get(f"{BALANCES}{other.pk}/").status_code == 404


# --- leave types & holidays (SPEC §7 settings, D-35) ---------------------------------------------------


def test_leave_types_everyone_reads_hr_writes(org):
    assert client_for(org["e1"]).get(LEAVE_TYPES).data["count"] == 3
    body = {"name": "Study", "annual_days": "5", "is_paid": True, "requires_balance": True}
    assert client_for(org["m1"]).post(LEAVE_TYPES, body, format="json").status_code == 403
    hr = client_for(org["hr"])
    res = hr.post(LEAVE_TYPES, body, format="json")
    assert res.status_code == 201, res.content
    assert hr.post(LEAVE_TYPES, body, format="json").status_code == 400  # unique per company
    assert hr.post(LEAVE_TYPES, {**body, "name": "Half", "annual_days": "2.3"}, format="json").status_code == 400
    assert AuditLog.objects.filter(action="leavetype.created", entity_id=str(res.data["id"])).exists()
    assert hr.delete(f"{LEAVE_TYPES}{res.data['id']}/").status_code == 204  # unused
    assert AuditLog.objects.filter(action="leavetype.deleted", entity_id=str(res.data["id"])).exists()


def test_D35_leave_type_in_use_cannot_be_deleted_or_switch_balance(org):
    hr = client_for(org["hr"])
    res = hr.delete(f"{LEAVE_TYPES}{org['annual'].pk}/")  # has balances
    assert res.status_code == 409
    assert res.data["error"]["code"] == "in_use"
    res = hr.patch(f"{LEAVE_TYPES}{org['annual'].pk}/", {"requires_balance": False}, format="json")
    assert res.status_code == 409
    assert hr.patch(f"{LEAVE_TYPES}{org['annual'].pk}/", {"annual_days": "22"}, format="json").status_code == 200
    request_leave(org["e1"], org["unpaid"], date(2026, 12, 1), date(2026, 12, 1))
    assert hr.delete(f"{LEAVE_TYPES}{org['unpaid'].pk}/").status_code == 409  # has a request


def test_D35_holiday_in_use_cannot_be_deleted_or_moved(org):
    hr = client_for(org["hr"])
    res = hr.post(HOLIDAYS, {"date": "2026-12-02", "name": "Fictional Day"}, format="json")
    assert res.status_code == 201
    holiday_url = f"{HOLIDAYS}{res.data['id']}/"
    assert client_for(org["e1"]).get(HOLIDAYS).data["count"] == 1
    assert client_for(org["e1"]).delete(holiday_url).status_code == 403
    leave = request_leave(org["e1"], org["annual"], date(2026, 12, 1), date(2026, 12, 3))
    assert leave.days == 2  # the holiday is excluded
    assert hr.delete(holiday_url).data["error"]["code"] == "in_use"
    assert hr.patch(holiday_url, {"date": "2026-12-09"}, format="json").status_code == 409
    assert hr.patch(holiday_url, {"name": "Renamed Day"}, format="json").status_code == 200
    services.cancel(leave, org["e1"].user)
    assert hr.delete(holiday_url).status_code == 204
    assert hr.post(HOLIDAYS, {"date": "2026-12-02", "name": "A"}, format="json").status_code == 201
    assert hr.post(HOLIDAYS, {"date": "2026-12-02", "name": "B"}, format="json").status_code == 400  # unique


# --- payroll helper (S4) -----------------------------------------------------------------------------


def test_unpaid_leave_days_counts_working_days_inside_the_month(org):
    PublicHoliday.objects.create(company=org["hr"].company, date=date(2026, 11, 3), name="Fictional Day")
    hr = org["hr"].user
    spanning = request_leave(org["e1"], org["unpaid"], date(2026, 10, 29), date(2026, 11, 4), actor=hr)
    services.approve(spanning, org["m1"].user)  # Nov part: Sun 1, Mon 2, (Tue 3 holiday), Wed 4 → 3
    request_leave(org["e1"], org["unpaid"], date(2026, 11, 16), date(2026, 11, 17), actor=hr)  # pending: ignored
    paid = request_leave(org["e1"], org["annual"], date(2026, 11, 9), date(2026, 11, 10), actor=hr)
    services.approve(paid, org["m1"].user)  # paid: ignored
    assert services.unpaid_leave_days(org["e1"], date(2026, 11, 1)) == Decimal("3")
    assert services.unpaid_leave_days(org["e1"], date(2026, 10, 1)) == Decimal("2")  # Thu 29, Sat 31 (Fri 30 off)
    assert services.unpaid_leave_days(org["e2"], date(2026, 11, 1)) == 0


# --- tenancy (BR-37; T-39, T-40) ---------------------------------------------------------------------


def test_T39_other_company_leave_is_invisible(org):
    leave = request_leave(org["e1"], org["annual"], date(2026, 12, 1), date(2026, 12, 1))
    horizon = CompanyFactory(slug="horizon-leave", name="Horizon")
    leave_types(horizon)
    other_hr = hire(Role.HR_ADMIN, company=horizon)
    client = client_for(other_hr)
    assert client.get(LEAVE_REQUESTS).data["count"] == 0
    assert client.get(url(leave)).status_code == 404
    assert client.post(url(leave, "approve")).status_code == 404
    assert client.get(LEAVE_TYPES).data["count"] == 3  # only their own
    assert client.delete(f"{LEAVE_TYPES}{org['annual'].pk}/").status_code == 404
    assert client.get(BALANCES).data["count"] == 2


def test_T40_cross_tenant_ids_are_400(org):
    horizon = CompanyFactory(slug="horizon-leave", name="Horizon")
    foreign = leave_types(horizon)["annual"]
    foreign_employee = hire(company=horizon)
    hr = client_for(org["hr"])
    res = post_request(hr, foreign, date(2026, 12, 1), date(2026, 12, 1))
    assert res.status_code == 400
    assert "leave_type" in res.data["error"]["fields"]
    res = post_request(hr, org["annual"], date(2026, 12, 1), date(2026, 12, 1), employee=foreign_employee.pk)
    assert res.status_code == 400
    assert "employee" in res.data["error"]["fields"]
    res = hr.post(HOLIDAYS, {"date": "2026-12-20", "name": "X", "company": horizon.pk}, format="json")
    assert res.status_code == 201
    assert PublicHoliday.objects.get(pk=res.data["id"]).company_id == org["hr"].company_id


def test_service_rejects_foreign_leave_type_defensively(org):
    foreign = leave_types(CompanyFactory(slug="horizon-x", name="X"))["annual"]
    with pytest.raises(BusinessRuleError) as exc:
        request_leave(org["e1"], foreign, date(2026, 12, 1), date(2026, 12, 1))
    assert exc.value.status_code == 400
