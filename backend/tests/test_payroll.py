"""S4-a — payroll (F10): BR-26…BR-30, BR-33, BR-36, BR-37, D-06, D-07, D-42…D-45; T-24…T-28, T-31,
T-39, T-40. Today = Tue 24 Nov 2026, work week Sat–Thu (D-08): Nov 2026 and Oct 2026 both have 26
working days (no public holidays in the test company)."""

import csv
import io
import threading
import time as time_module
from datetime import date, datetime, time, timedelta
from decimal import Decimal

import pytest
from django.core.management import call_command
from django.db import DatabaseError, connection, transaction
from django.utils import timezone

from apps.accounts.models import Role
from apps.attendance.models import Attendance, AttendanceStatus
from apps.audit.models import AuditLog
from apps.core.exceptions import BusinessRuleError, business_rule_from_db_error
from apps.employees.models import Employee, EmployeeStatus
from apps.leave.models import LeaveRequest, LeaveStatus
from apps.organization.models import Company, Department
from apps.payroll import services
from apps.payroll.calculations import NegativeNetError, calculate, prorated_base
from apps.payroll.models import CompanyMismatchError, PayrollInput, PayrollPeriod, PayrollStatus

from .factories import CompanyFactory, default_company
from .leave_helpers import (
    client_for,
    frozen_calendar,  # noqa: F401 (autouse fixture)
    hire,
    leave_types,
    org,  # noqa: F401 (fixture)
    run_parallel,
)

pytestmark = pytest.mark.django_db

PERIODS = "/api/v1/payroll-periods/"
INPUTS = "/api/v1/payroll-inputs/"
PAYSLIPS = "/api/v1/payslips/"
NOV = date(2026, 11, 1)
OCT = date(2026, 10, 1)
TAX = Decimal("0.05")


# --- helpers ---------------------------------------------------------------------------------


def generate(org, month=NOV, company=None):
    return services.generate_period(company or default_company(), month, org["payroll"].user)


def approved(org, month=NOV):
    period = generate(org, month)
    services.submit(period, org["payroll"].user)
    return services.approve(period, org["hr"].user)


def input_of(period, employee) -> PayrollInput:
    return PayrollInput.objects.get(period=period, employee=employee)


def work(employee, day: date, worked_hours: str):
    tz = timezone.get_current_timezone()
    start = timezone.make_aware(datetime.combine(day, time(8, 0)), tz)
    Attendance.objects.create(
        company_id=employee.company_id, employee=employee, date=day, clock_in=start,
        clock_out=start + timedelta(hours=float(worked_hours)), hours=Decimal(worked_hours),
        status=AttendanceStatus.COMPLETE,
    )


def unpaid_leave(employee, types, start: date, end: date, days: str):
    LeaveRequest.objects.create(
        company_id=employee.company_id, employee=employee, leave_type=types["unpaid"],
        start_date=start, end_date=end, days=Decimal(days), status=LeaveStatus.APPROVED,
    )


def error_code(res) -> str:
    return res.json()["error"]["code"]


# --- T-24 / BR-27: calculation ---------------------------------------------------------------


def test_T24_spec_example_matches_the_written_formula():
    """SPEC §6: Nov 2026, 26 working days, base 1,200.00, full month, overtime 6 h, unpaid 2 days,
    allowances 100.00 → net 1,196.63. Each value re-derived here from the formula."""
    result = calculate(
        base_salary=Decimal("1200.00"), working_days=26, days_worked=26, overtime_hours=Decimal("6"),
        unpaid_days=Decimal("2"), allowances=Decimal("100.00"), other_deductions=Decimal("0"), tax_rate=TAX,
    )
    daily = Decimal("1200.00") / 26
    hourly = daily / 8
    assert result["daily_rate"] == Decimal("46.153846")
    assert result["hourly_rate"] == Decimal("5.769231")
    assert result["prorated_base"] == Decimal("1200.00")
    assert result["overtime_pay"] == Decimal("51.92") == (6 * hourly * Decimal("1.5")).quantize(Decimal("0.01"))
    assert result["unpaid_deduction"] == Decimal("92.31") == (2 * daily).quantize(Decimal("0.01"))
    assert result["gross"] == Decimal("1259.61") == Decimal("1200.00") - Decimal("92.31") + Decimal("51.92") + 100
    assert result["tax"] == Decimal("62.98")  # 62.9805 → 62.98
    assert result["net"] == Decimal("1196.63")


def test_mid_month_joiner_is_prorated():
    """Hired Sat 21 Nov 2026: 21–30 Nov = 9 working days of 26 (Fri 27 is the weekend)."""
    assert prorated_base(Decimal("1300.00"), 26, 9) == Decimal("450.00")
    result = calculate(Decimal("1400.00"), 26, 9, 0, 0, 0, 0, TAX)
    assert result["prorated_base"] == Decimal("484.62")  # 1400 × 9 / 26 = 484.615…
    assert result["tax"] == Decimal("24.23")
    assert result["net"] == Decimal("460.39")


def test_rounding_is_half_up_per_component():
    # 0.125 must round up to 0.13 (banker's rounding would give 0.12).
    result = calculate(Decimal("26.00"), 26, 26, 0, 0, Decimal("0.125"), 0, Decimal("0"))
    assert result["allowances"] == Decimal("0.13")


def test_negative_net_and_bad_days_are_refused():
    with pytest.raises(NegativeNetError):
        calculate(Decimal("1000.00"), 26, 26, 0, 0, 0, Decimal("2000.00"), TAX)
    with pytest.raises(ValueError):
        calculate(Decimal("1000.00"), 0, 0, 0, 0, 0, 0, TAX)
    with pytest.raises(ValueError):
        calculate(Decimal("1000.00"), 26, 27, 0, 0, 0, 0, TAX)


def test_T24_generated_input_matches_hand_computed_values(org):
    """End to end: attendance overtime (2 × 3 h) and approved unpaid leave (Mon 9 – Tue 10 Nov)
    feed the generated input; Payroll adds the 100.00 allowance through the API → 1,196.63."""
    e1 = org["e1"]
    Employee.objects.filter(pk=e1.pk).update(base_salary=Decimal("1200.00"))
    work(e1, date(2026, 11, 2), "11.00")
    work(e1, date(2026, 11, 3), "11.00")
    unpaid_leave(e1, org, date(2026, 11, 9), date(2026, 11, 10), "2")

    period = generate(org)
    item = input_of(period, e1)
    assert (item.working_days, item.days_worked) == (26, 26)
    assert item.overtime_hours == Decimal("6.00")
    assert item.unpaid_days == Decimal("2")
    assert item.overtime_pay == Decimal("51.92")
    assert item.unpaid_deduction == Decimal("92.31")

    res = client_for(org["payroll"]).patch(f"{INPUTS}{item.pk}/", {"allowances": "100.00"}, format="json")
    assert res.status_code == 200, res.content
    assert (res.data["gross"], res.data["tax"], res.data["net"]) == ("1259.61", "62.98", "1196.63")


def test_generated_input_for_mid_month_hire(org):
    joiner = hire(hire_date=date(2026, 11, 21))
    Employee.objects.filter(pk=joiner.pk).update(base_salary=Decimal("1300.00"))
    item = input_of(generate(org), joiner)
    assert (item.working_days, item.days_worked) == (26, 9)
    assert item.prorated_base == Decimal("450.00")
    assert item.gross == Decimal("450.00")
    assert item.net == Decimal("427.50")


# --- BR-26: generate --------------------------------------------------------------------------


def test_generate_creates_draft_with_one_input_per_payable_employee(org):
    res = client_for(org["payroll"]).post(PERIODS, {"month": "2026-11"}, format="json")
    assert res.status_code == 201, res.content
    assert res.data["status"] == "draft"
    assert res.data["month"] == "2026-11-01"
    assert res.data["input_count"] == 6
    assert res.data["total_net"] == "5700.00"  # 6 × (1000 − 5 %)
    period = PayrollPeriod.objects.get(pk=res.data["id"])
    assert period.prepared_by == org["payroll"].user
    assert AuditLog.objects.filter(action="payrollperiod.generated", entity_id=str(period.pk)).exists()


def test_T25_same_month_twice_is_period_exists(org):
    client = client_for(org["payroll"])
    assert client.post(PERIODS, {"month": "2026-11"}, format="json").status_code == 201
    res = client.post(PERIODS, {"month": "2026-11"}, format="json")
    assert res.status_code == 409
    assert error_code(res) == "period_exists"
    assert PayrollPeriod.objects.count() == 1


@pytest.mark.parametrize("month", ["2026-13", "11-2026", "2026-1", "", "2026-11-05"])
def test_generate_rejects_bad_month_format(org, month):
    res = client_for(org["payroll"]).post(PERIODS, {"month": month}, format="json")
    assert res.status_code == 400
    assert "month" in res.json()["error"]["fields"]


def test_generate_skips_future_hires_and_T31_terminated(org):
    Employee.objects.filter(pk=org["e2"].pk).update(status=EmployeeStatus.TERMINATED)
    future = hire(hire_date=date(2026, 12, 1))
    period = generate(org)
    employees = set(period.inputs.values_list("employee_id", flat=True))
    assert org["e2"].pk not in employees
    assert future.pk not in employees
    assert org["e1"].pk in employees


def test_employment_end_date_is_none_until_offboarding(org):
    assert services.employment_end_date(org["e1"]) is None


def test_employment_end_date_limits_days_worked(org, monkeypatch):
    """S5 will fill employment_end_date; generation already prorates by it and skips those who
    left before the month."""
    ends = {org["e1"].pk: date(2026, 11, 10), org["e2"].pk: date(2026, 10, 31)}
    monkeypatch.setattr(services, "employment_end_date", lambda e: ends.get(e.pk))
    period = generate(org)
    assert input_of(period, org["e1"]).days_worked == 9  # 1–10 Nov minus Fri 6
    assert not period.inputs.filter(employee=org["e2"]).exists()


# --- BR-28: edit draft only, manual fields only -----------------------------------------------


def test_payroll_edits_manual_fields_and_totals_are_recomputed(org):
    item = input_of(generate(org), org["e1"])
    res = client_for(org["payroll"]).patch(
        f"{INPUTS}{item.pk}/", {"allowances": "200.00", "other_deductions": "10.00", "note": "Transport"}, format="json"
    )
    assert res.status_code == 200, res.content
    assert (res.data["gross"], res.data["tax"], res.data["net"]) == ("1200.00", "60.00", "1130.00")
    log = AuditLog.objects.get(action="payrollinput.updated", entity_id=str(item.pk))
    assert log.actor == org["payroll"].user
    assert log.changes["allowances"] == ["0.00", "200.00"]
    assert log.changes["net"] == ["950.00", "1130.00"]


@pytest.mark.parametrize("field", ["gross", "net", "base", "overtime_hours", "employee_name", "working_days"])
def test_auto_fields_are_read_only(org, field):
    item = input_of(generate(org), org["e1"])
    res = client_for(org["payroll"]).patch(f"{INPUTS}{item.pk}/", {field: "1"}, format="json")
    assert res.status_code == 400
    assert field in res.json()["error"]["fields"]


def test_negative_amounts_are_400(org):
    item = input_of(generate(org), org["e1"])
    res = client_for(org["payroll"]).patch(f"{INPUTS}{item.pk}/", {"allowances": "-1"}, format="json")
    assert res.status_code == 400
    assert "allowances" in res.json()["error"]["fields"]


def test_edit_that_makes_net_negative_is_400_field_error(org):
    item = input_of(generate(org), org["e1"])
    res = client_for(org["payroll"]).patch(f"{INPUTS}{item.pk}/", {"other_deductions": "5000.00"}, format="json")
    assert res.status_code == 400
    assert "other_deductions" in res.json()["error"]["fields"]
    item.refresh_from_db()
    assert item.other_deductions == 0 and item.net == Decimal("950.00")


def test_edit_while_in_review_is_invalid_transition(org):
    period = generate(org)
    services.submit(period, org["payroll"].user)
    item = input_of(period, org["e1"])
    res = client_for(org["payroll"]).patch(f"{INPUTS}{item.pk}/", {"allowances": "5"}, format="json")
    assert res.status_code == 409
    assert error_code(res) == "invalid_transition"


def test_hr_cannot_edit_inputs(org):
    item = input_of(generate(org), org["e1"])
    res = client_for(org["hr"]).patch(f"{INPUTS}{item.pk}/", {"allowances": "5"}, format="json")
    assert res.status_code == 403


def test_put_and_delete_are_not_allowed(org):
    item = input_of(generate(org), org["e1"])
    client = client_for(org["payroll"])
    assert client.put(f"{INPUTS}{item.pk}/", {"allowances": "5"}, format="json").status_code == 405
    assert client.delete(f"{INPUTS}{item.pk}/").status_code == 405
    assert client.delete(f"{PERIODS}{item.period_id}/").status_code == 405


# --- recalculate ------------------------------------------------------------------------------


def test_recalculate_refreshes_auto_fields_and_keeps_manual_ones(org):
    period = generate(org)
    item = input_of(period, org["e1"])
    services.update_input(item, org["payroll"].user, {"allowances": Decimal("50"), "note": "Kept"})
    work(org["e1"], date(2026, 11, 2), "10.00")  # +2 h overtime
    Employee.objects.filter(pk=org["e1"].pk).update(base_salary=Decimal("1300.00"))
    newcomer = hire(hire_date=date(2026, 11, 21))

    res = client_for(org["payroll"]).post(f"{PERIODS}{period.pk}/recalculate/")
    assert res.status_code == 200, res.content
    item.refresh_from_db()
    assert item.base == Decimal("1300.00")
    assert item.overtime_hours == Decimal("2.00")
    assert item.overtime_pay == Decimal("18.75")  # 2 × 1300/26/8 × 1.5
    assert (item.allowances, item.note) == (Decimal("50.00"), "Kept")
    assert item.gross == Decimal("1368.75")
    assert period.inputs.filter(employee=newcomer).exists()
    log = AuditLog.objects.get(action="payrollperiod.recalculated")
    assert log.changes == {"created": 1, "updated": 6, "removed": 0}


def test_recalculate_removes_inputs_of_employees_no_longer_payable(org):
    period = generate(org)
    Employee.objects.filter(pk=org["e2"].pk).update(status=EmployeeStatus.TERMINATED)
    services.recalculate(period, org["payroll"].user)
    assert not period.inputs.filter(employee=org["e2"]).exists()


def test_recalculate_with_negative_net_is_400_and_changes_nothing(org):
    """D-44: all or nothing. e1 had deductions that only fit before 5 unpaid days were approved;
    e2's new overtime must not be applied either."""
    period = generate(org)
    e1_item = input_of(period, org["e1"])
    services.update_input(e1_item, org["payroll"].user, {"allowances": Decimal("500"), "other_deductions": Decimal("1400")})
    unpaid_leave(org["e1"], org, date(2026, 11, 14), date(2026, 11, 18), "5")
    work(org["e2"], date(2026, 11, 2), "12.00")
    before = {i.pk: (i.unpaid_days, i.overtime_hours, i.net, i.updated_at) for i in period.inputs.all()}

    res = client_for(org["payroll"]).post(f"{PERIODS}{period.pk}/recalculate/")
    assert res.status_code == 400
    body = res.json()["error"]
    assert body["code"] == "negative_net"
    assert body["fields"]["employee_no"] == [org["e1"].employee_no]
    after = {i.pk: (i.unpaid_days, i.overtime_hours, i.net, i.updated_at) for i in period.inputs.all()}
    assert after == before
    assert not AuditLog.objects.filter(action="payrollperiod.recalculated").exists()


def test_recalculate_only_in_draft(org):
    period = generate(org)
    services.submit(period, org["payroll"].user)
    res = client_for(org["payroll"]).post(f"{PERIODS}{period.pk}/recalculate/")
    assert res.status_code == 409
    assert error_code(res) == "invalid_transition"


# --- transitions, BR-30 (four eyes) -----------------------------------------------------------


def test_submit_approve_flow_is_audited_with_actors(org):
    period = generate(org)
    res = client_for(org["payroll"]).post(f"{PERIODS}{period.pk}/submit/")
    assert res.status_code == 200 and res.data["status"] == "in_review" and res.data["submitted_at"]
    res = client_for(org["hr"]).post(f"{PERIODS}{period.pk}/approve/")
    assert res.status_code == 200, res.content
    assert res.data["status"] == "approved" and res.data["is_locked"] is True
    assert res.data["approved_by"] == org["hr"].user.pk and res.data["approved_at"]
    submitted = AuditLog.objects.get(action="payrollperiod.submitted", entity_id=str(period.pk))
    approved_log = AuditLog.objects.get(action="payrollperiod.approved", entity_id=str(period.pk))
    assert submitted.actor == org["payroll"].user
    assert submitted.changes["status"] == ["draft", "in_review"]
    assert approved_log.actor == org["hr"].user
    assert approved_log.changes["status"] == ["in_review", "approved"]
    assert approved_log.changes["prepared_by"] == org["payroll"].user.pk


def test_T28_payroll_officer_cannot_approve(org):
    period = generate(org)
    services.submit(period, org["payroll"].user)
    res = client_for(org["payroll"]).post(f"{PERIODS}{period.pk}/approve/")
    assert res.status_code == 403
    assert error_code(res) == "forbidden"
    period.refresh_from_db()
    assert period.status == PayrollStatus.IN_REVIEW


def test_T28_preparer_cannot_approve_even_as_hr(org):
    """BR-30: the endpoint itself refuses the preparer, whatever their role (here an HR Admin who
    generated the period, e.g. a user whose role changed)."""
    period = services.generate_period(default_company(), NOV, org["hr"].user)
    services.submit(period, org["payroll"].user)
    res = client_for(org["hr"]).post(f"{PERIODS}{period.pk}/approve/")
    assert res.status_code == 403
    assert error_code(res) == "forbidden"
    period.refresh_from_db()
    assert period.status == PayrollStatus.IN_REVIEW
    with pytest.raises(BusinessRuleError) as exc:
        services.approve(period, org["hr"].user)
    assert exc.value.code == "forbidden" and exc.value.status_code == 403


def test_hr_cannot_generate_or_submit(org):
    period = generate(org)
    client = client_for(org["hr"])
    assert client.post(PERIODS, {"month": "2026-10"}, format="json").status_code == 403
    assert client.post(f"{PERIODS}{period.pk}/submit/").status_code == 403
    assert client.post(f"{PERIODS}{period.pk}/recalculate/").status_code == 403


def test_approve_a_draft_is_invalid_transition(org):
    period = generate(org)
    res = client_for(org["hr"]).post(f"{PERIODS}{period.pk}/approve/")
    assert res.status_code == 409
    assert error_code(res) == "invalid_transition"


def test_return_requires_note_then_back_to_draft_and_editable(org):
    period = generate(org)
    services.submit(period, org["payroll"].user)
    hr = client_for(org["hr"])
    res = hr.post(f"{PERIODS}{period.pk}/return/", {"return_note": "  "}, format="json")
    assert res.status_code == 400
    assert "return_note" in res.json()["error"]["fields"]

    res = hr.post(f"{PERIODS}{period.pk}/return/", {"return_note": "Check Brian's overtime"}, format="json")
    assert res.status_code == 200, res.content
    assert res.data["status"] == "draft"
    assert res.data["return_note"] == "Check Brian's overtime"
    assert res.data["submitted_at"] is None
    log = AuditLog.objects.get(action="payrollperiod.returned")
    assert log.actor == org["hr"].user and log.changes["return_note"] == "Check Brian's overtime"

    item = input_of(period, org["e1"])
    payroll = client_for(org["payroll"])
    assert payroll.patch(f"{INPUTS}{item.pk}/", {"allowances": "20"}, format="json").status_code == 200
    assert payroll.post(f"{PERIODS}{period.pk}/submit/").status_code == 200
    assert hr.post(f"{PERIODS}{period.pk}/approve/").status_code == 200


def test_return_of_draft_is_invalid_transition(org):
    period = generate(org)
    res = client_for(org["hr"]).post(f"{PERIODS}{period.pk}/return/", {"return_note": "x"}, format="json")
    assert res.status_code == 409 and error_code(res) == "invalid_transition"


def test_status_is_not_writable(org):
    period = generate(org)
    res = client_for(org["payroll"]).patch(f"{PERIODS}{period.pk}/", {"status": "approved"}, format="json")
    assert res.status_code == 405


# --- BR-29: the lock, every path ---------------------------------------------------------------


def test_T26_api_edit_after_approve_is_payroll_locked(org):
    period = approved(org)
    item = input_of(period, org["e1"])
    payroll, hr = client_for(org["payroll"]), client_for(org["hr"])
    res = payroll.patch(f"{INPUTS}{item.pk}/", {"allowances": "5"}, format="json")
    assert res.status_code == 409 and error_code(res) == "payroll_locked"
    for client, url, body in (
        (payroll, f"{PERIODS}{period.pk}/recalculate/", None),
        (payroll, f"{PERIODS}{period.pk}/submit/", None),
        (hr, f"{PERIODS}{period.pk}/approve/", None),
        (hr, f"{PERIODS}{period.pk}/return/", {"return_note": "Reopen"}),
    ):
        res = client.post(url, body, format="json")
        assert res.status_code == 409, url
        assert error_code(res) == "payroll_locked", url


def test_T27_model_save_and_delete_are_refused(org):
    period = approved(org)
    item = input_of(period, org["e1"])
    item.allowances = Decimal("1")
    for action in (item.save, item.delete, period.save, period.delete):
        with pytest.raises(BusinessRuleError) as exc:
            action()
        assert exc.value.code == "payroll_locked"
    draft = generate(org, OCT)
    moved = input_of(period, org["e2"])
    moved.period = draft  # moving an input out of an approved period
    with pytest.raises(BusinessRuleError) as exc:
        moved.save()
    assert exc.value.code == "payroll_locked"


def test_bulk_writes_on_draft_rows_still_work(org):
    period = generate(org)
    assert PayrollInput.objects.filter(period=period).update(note="bulk") == 6
    assert PayrollPeriod.objects.filter(pk=period.pk).update(return_note="x") == 1


def test_T27_queryset_update_and_delete_are_refused(org):
    period = approved(org)
    draft = generate(org, OCT)
    for action in (
        lambda: PayrollInput.objects.filter(period=period).update(allowances=Decimal("1")),
        lambda: PayrollInput.objects.all().update(note="bulk"),  # mixed draft + approved rows
        lambda: PayrollInput.objects.filter(period=period).delete(),
        lambda: PayrollInput.objects.filter(period=draft).update(period=period),  # move INTO approved
        lambda: PayrollPeriod.objects.filter(pk=period.pk).update(return_note="x"),
        lambda: PayrollPeriod.objects.filter(pk=period.pk).delete(),
    ):
        with pytest.raises(BusinessRuleError) as exc:
            action()
        assert exc.value.code == "payroll_locked"
    assert input_of(period, org["e1"]).allowances == 0


def _raw(sql, params):
    """Run SQL in a savepoint; return the DatabaseError it raised (or None)."""
    try:
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute(sql, params)
    except DatabaseError as exc:
        return exc
    return None


def test_T27_trigger_refuses_raw_sql_on_approved_payroll(org):
    period = approved(org)
    draft = generate(org, OCT)
    item = input_of(period, org["e1"])
    draft_item = input_of(draft, org["e1"])
    statements = [
        ("UPDATE payroll_payrollinput SET allowances = 999 WHERE id = %s", [item.pk]),
        ("DELETE FROM payroll_payrollinput WHERE id = %s", [item.pk]),
        ("UPDATE payroll_payrollinput SET period_id = %s WHERE id = %s", [draft.pk, item.pk]),  # move out
        ("UPDATE payroll_payrollinput SET period_id = %s WHERE id = %s", [period.pk, draft_item.pk]),  # move in
        (
            "INSERT INTO payroll_payrollinput (created_at, updated_at, company_id, period_id, employee_id, employee_name,"
            " employee_no, department_name, job_title, working_days, days_worked, base, overtime_hours, overtime_pay,"
            " unpaid_days, unpaid_deduction, gross, tax, net, allowances, other_deductions, note)"
            " SELECT now(), now(), company_id, %s, %s, 'x', 'x', 'x', 'x', 26, 26, 1, 0, 0, 0, 0, 1, 0, 1, 0, 0, ''"
            " FROM payroll_payrollperiod WHERE id = %s",
            [period.pk, hire().pk, period.pk],
        ),
        ("UPDATE payroll_payrollperiod SET status = 'draft' WHERE id = %s", [period.pk]),
        ("DELETE FROM payroll_payrollperiod WHERE id = %s", [period.pk]),
    ]
    for sql, params in statements:
        exc = _raw(sql, params)
        assert exc is not None, sql
        assert str(exc).startswith("payroll_locked:"), (sql, str(exc))
        mapped = business_rule_from_db_error(exc)
        assert mapped is not None and mapped.code == "payroll_locked" and mapped.status_code == 409
    item.refresh_from_db()
    period.refresh_from_db()
    assert item.allowances == 0 and period.status == PayrollStatus.APPROVED
    # The trigger does not block draft rows.
    assert _raw("UPDATE payroll_payrollinput SET note = 'ok' WHERE id = %s", [draft_item.pk]) is None


def test_trigger_error_reaching_the_api_is_409_payroll_locked(org, monkeypatch):
    """If the service and model checks were bypassed, the trigger still answers, as 409."""
    period = approved(org)
    item = input_of(period, org["e1"])
    monkeypatch.setattr(services, "_require_draft", lambda *a, **k: None)
    monkeypatch.setattr(PayrollInput, "_period_status", lambda self, period_id: None)
    res = client_for(org["payroll"]).patch(f"{INPUTS}{item.pk}/", {"allowances": "5"}, format="json")
    assert res.status_code == 409
    assert error_code(res) == "payroll_locked"
    item.refresh_from_db()
    assert item.allowances == 0


def test_other_database_errors_are_not_mapped():
    assert business_rule_from_db_error(DatabaseError("deadlock detected")) is None
    assert business_rule_from_db_error(ValueError("payroll_locked: x")) is None


def test_admin_cannot_add_change_or_delete(org, rf):
    from django.contrib.admin.sites import site

    period = approved(org)
    request = rf.get("/")
    request.user = org["hr"].user
    for model in (PayrollPeriod, PayrollInput):
        admin = site._registry[model]
        assert not admin.has_add_permission(request)
        assert not admin.has_delete_permission(request, period)
    assert set(site._registry[PayrollPeriod].readonly_fields) >= {"status", "month", "approved_by"}


# --- concurrency (approve vs edit) ------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_parallel_approve_and_service_edit_never_leave_unapproved_changes(frozen_calendar):
    leave_types()
    hr, payroll, employee = hire(Role.HR_ADMIN), hire(Role.PAYROLL_OFFICER), hire()
    period = services.generate_period(default_company(), NOV, payroll.user)
    services.submit(period, payroll.user)
    item = input_of(period, employee)
    results = run_parallel(
        lambda: services.approve(period, hr.user),
        lambda: services.update_input(item, payroll.user, {"allowances": Decimal("99")}),
    )
    assert results[0][0] == "ok"
    assert results[1] in (("err", "invalid_transition"), ("err", "payroll_locked"))
    item.refresh_from_db()
    assert PayrollPeriod.objects.get(pk=period.pk).status == PayrollStatus.APPROVED
    assert item.allowances == 0 and item.net == Decimal("950.00")


def _in_thread(fn):
    box = {}

    def run():
        try:
            box["result"] = fn()
        except Exception as exc:  # noqa: BLE001 - reported to the test
            box["error"] = exc
        finally:
            connection.close()

    thread = threading.Thread(target=run)
    thread.start()
    return thread, box


@pytest.mark.django_db(transaction=True)
def test_edit_in_flight_completes_before_the_approval_reads_the_period(frozen_calendar):
    """An input write that has not committed yet holds the period FOR SHARE (trigger): the
    approval waits for it, so the edit is part of what gets approved — never lost or slipped in
    after. (A write path below the service, which would refuse it in review.)"""
    leave_types()
    hr, payroll, employee = hire(Role.HR_ADMIN), hire(Role.PAYROLL_OFFICER), hire()
    period = services.generate_period(default_company(), NOV, payroll.user)
    services.submit(period, payroll.user)
    item_id = input_of(period, employee).pk
    edited, release = threading.Event(), threading.Event()

    def edit():
        with transaction.atomic():
            item = PayrollInput.objects.get(pk=item_id)
            item.allowances = Decimal("50.00")
            services._apply_totals(item)
            item.save()
            edited.set()
            release.wait(10)

    editor, edit_box = _in_thread(edit)
    assert edited.wait(10)
    approver, approve_box = _in_thread(lambda: services.approve(period, hr.user))
    time_module.sleep(0.5)
    assert approver.is_alive(), "approval must wait for the uncommitted edit"
    release.set()
    editor.join(10)
    approver.join(10)
    assert "error" not in edit_box and "error" not in approve_box, (edit_box, approve_box)
    item = PayrollInput.objects.get(pk=item_id)
    assert PayrollPeriod.objects.get(pk=period.pk).status == PayrollStatus.APPROVED
    assert item.allowances == Decimal("50.00") and item.net == Decimal("997.50")


@pytest.mark.django_db(transaction=True)
def test_edit_racing_an_uncommitted_approval_is_payroll_locked(frozen_calendar):
    """The approval holds the period row; a write that passed the app-level check (the approval
    was not committed yet) blocks in the trigger and, once the approval commits, is refused."""
    leave_types()
    hr, payroll, employee = hire(Role.HR_ADMIN), hire(Role.PAYROLL_OFFICER), hire()
    period = services.generate_period(default_company(), NOV, payroll.user)
    services.submit(period, payroll.user)
    item_id = input_of(period, employee).pk
    approved_event, release = threading.Event(), threading.Event()

    def approve_and_hold():
        with transaction.atomic():
            services.approve(period, hr.user)
            approved_event.set()
            release.wait(10)

    def edit():
        item = PayrollInput.objects.get(pk=item_id)
        item.allowances = Decimal("50.00")
        services._apply_totals(item)
        item.save()  # model check reads 'in_review' (approval not committed) → trigger decides

    approver, approve_box = _in_thread(approve_and_hold)
    assert approved_event.wait(10)
    editor, edit_box = _in_thread(edit)
    time_module.sleep(0.5)
    assert editor.is_alive(), "the edit must wait for the approval's row lock"
    release.set()
    approver.join(10)
    editor.join(10)
    assert "error" not in approve_box, approve_box
    error = edit_box.get("error")
    assert error is not None, "edit must be refused"
    code = getattr(error, "code", None) or getattr(business_rule_from_db_error(error), "code", None)
    assert code == "payroll_locked", repr(error)
    item = PayrollInput.objects.get(pk=item_id)
    assert item.allowances == 0 and item.net == Decimal("950.00")


@pytest.mark.django_db(transaction=True)
def test_concurrent_generate_of_same_month_creates_one_period(frozen_calendar):
    leave_types()
    payroll = hire(Role.PAYROLL_OFFICER)
    company = default_company()
    results = run_parallel(
        lambda: services.generate_period(company, NOV, payroll.user),
        lambda: services.generate_period(company, NOV, payroll.user),
    )
    assert sorted(r[0] for r in results) == ["err", "ok"], results
    assert [r[1] for r in results if r[0] == "err"] == ["period_exists"]
    assert PayrollPeriod.objects.count() == 1


# --- D-42: snapshots ---------------------------------------------------------------------------


def test_approved_payslip_keeps_the_snapshot_after_employee_changes(org):
    e1 = org["e1"]
    old_name, old_department = e1.user.full_name, e1.department.name
    period = approved(org, OCT)
    new_department = Department.objects.create(company=default_company(), name="Renamed Dept")
    Employee.objects.filter(pk=e1.pk).update(department=new_department, job_title="New title")
    e1.user.full_name = "Changed Name"
    e1.user.save(update_fields=["full_name"])

    item = input_of(period, e1)
    res = client_for(e1).get(f"{PAYSLIPS}{item.pk}/")
    assert res.status_code == 200, res.content
    assert res.data["employee_name"] == old_name
    assert res.data["department_name"] == old_department
    assert res.data["job_title"] == "Fictional role"

    csv_text = client_for(org["hr"]).get(f"{PERIODS}{period.pk}/export/").content.decode()
    assert old_name in csv_text and "Changed Name" not in csv_text and "Renamed Dept" not in csv_text


def test_recalculate_refreshes_snapshot_while_draft(org):
    period = generate(org)
    org["e1"].user.full_name = "Renamed Person"
    org["e1"].user.save(update_fields=["full_name"])
    services.recalculate(period, org["payroll"].user)
    assert input_of(period, org["e1"]).employee_name == "Renamed Person"


# --- BR-37: cross-company integrity ------------------------------------------------------------


def test_input_with_employee_or_period_of_another_company_is_refused(org):
    other = CompanyFactory(slug="horizon", name="Horizon Logistics")
    stranger = hire(company=other)
    period = generate(org)
    fields = dict(
        employee_name="x", employee_no="x", department_name="x", job_title="x",
        working_days=26, days_worked=26, base=Decimal("1"),
    )
    with pytest.raises(CompanyMismatchError):
        PayrollInput(company_id=period.company_id, period=period, employee=stranger, **fields).save()
    with pytest.raises(CompanyMismatchError):
        PayrollInput(company=other, period=period, employee=stranger, **fields).save()
    exc = _raw(
        "UPDATE payroll_payrollinput SET employee_id = %s WHERE id = %s", [stranger.pk, input_of(period, org["e1"]).pk]
    )
    assert exc is not None and str(exc).startswith("company_mismatch:")


def test_trigger_company_mismatch_maps_to_409(org, rf):
    """The trigger's company_mismatch (raw SQL, below every app check) is a 409, never a 500."""
    from apps.core.exceptions import exception_handler

    stranger = hire(company=CompanyFactory(slug="horizon", name="Horizon Logistics"))
    item = input_of(generate(org), org["e1"])
    exc = _raw("UPDATE payroll_payrollinput SET employee_id = %s WHERE id = %s", [stranger.pk, item.pk])
    assert exc is not None and str(exc).startswith("company_mismatch:")
    mapped = business_rule_from_db_error(exc)
    assert mapped.code == "company_mismatch" and mapped.status_code == 409
    response = exception_handler(exc, {"request": rf.get("/")})
    assert response.status_code == 409
    assert response.data["error"]["code"] == "company_mismatch"
    item.refresh_from_db()
    assert item.employee_id == org["e1"].pk


def test_generate_never_includes_other_company_employees(org):
    other = CompanyFactory(slug="horizon", name="Horizon Logistics")
    stranger = hire(company=other)
    period = generate(org)
    assert not period.inputs.filter(employee=stranger).exists()
    assert set(period.inputs.values_list("company_id", flat=True)) == {period.company_id}


@pytest.fixture
def two_tenants(org):
    other = CompanyFactory(slug="horizon", name="Horizon Logistics")
    leave_types(other)
    horizon = {"hr": hire(Role.HR_ADMIN, company=other), "payroll": hire(Role.PAYROLL_OFFICER, company=other)}
    horizon["employee"] = hire(company=other)
    omni_period = approved(org)
    horizon_period = services.generate_period(other, NOV, horizon["payroll"].user)
    return {"omni": omni_period, "horizon": horizon_period, "other": other, **{f"h_{k}": v for k, v in horizon.items()}}


def test_T39_other_company_payroll_is_404(org, two_tenants):
    omni_period = two_tenants["omni"]
    omni_item = input_of(omni_period, org["e1"])
    hr, payroll = client_for(two_tenants["h_hr"]), client_for(two_tenants["h_payroll"])

    listed = hr.get(PERIODS).data["results"]
    assert [p["id"] for p in listed] == [two_tenants["horizon"].pk]
    assert all(i["period"] == two_tenants["horizon"].pk for i in payroll.get(INPUTS).data["results"])
    assert all(i["period"] == two_tenants["horizon"].pk for i in hr.get(PAYSLIPS).data["results"])

    for client, method, url in (
        (hr, "get", f"{PERIODS}{omni_period.pk}/"),
        (hr, "get", f"{PERIODS}{omni_period.pk}/export/"),
        (hr, "post", f"{PERIODS}{omni_period.pk}/approve/"),
        (payroll, "post", f"{PERIODS}{omni_period.pk}/recalculate/"),
        (payroll, "get", f"{INPUTS}{omni_item.pk}/"),
        (payroll, "patch", f"{INPUTS}{omni_item.pk}/"),
        (hr, "get", f"{PAYSLIPS}{omni_item.pk}/"),
        (client_for(two_tenants["h_employee"]), "get", f"{PAYSLIPS}{omni_item.pk}/"),
    ):
        res = getattr(client, method)(url, {}, format="json") if method != "get" else client.get(url)
        assert res.status_code == 404, (method, url, res.status_code)


def test_T39_same_month_in_two_companies_is_allowed(org, two_tenants):
    assert two_tenants["omni"].month == two_tenants["horizon"].month == NOV


def test_T40_company_in_body_is_ignored(org):
    other = CompanyFactory(slug="horizon", name="Horizon Logistics")
    res = client_for(org["payroll"]).post(PERIODS, {"month": "2026-09", "company": other.pk}, format="json")
    assert res.status_code == 201
    assert PayrollPeriod.objects.get(pk=res.data["id"]).company_id == default_company().pk


# --- payslips & RBAC (BR-33) --------------------------------------------------------------------


def test_employee_sees_only_own_approved_payslips(org):
    october = approved(org, OCT)
    november = generate(org)  # draft
    e1 = client_for(org["e1"])
    listed = e1.get(PAYSLIPS).data["results"]
    assert [(p["period"], p["employee"]) for p in listed] == [(october.pk, org["e1"].pk)]
    own = listed[0]
    assert own["company_name"] == "Acme Test Co"
    assert own["employee_no"] == org["e1"].employee_no
    assert own["period_label"] == "2026-10"
    assert own["net"] == "950.00" and own["prorated_base"] == "1000.00"

    assert e1.get(f"{PAYSLIPS}{input_of(november, org['e1']).pk}/").status_code == 404  # draft
    assert e1.get(f"{PAYSLIPS}{input_of(october, org['e2']).pk}/").status_code == 404  # someone else's


def test_in_review_never_appears_as_payslip(org):
    period = generate(org)
    services.submit(period, org["payroll"].user)
    for role in ("hr", "payroll", "e1"):
        client = client_for(org[role])
        assert client.get(PAYSLIPS).data["count"] == 0
        assert client.get(f"{PAYSLIPS}{input_of(period, org['e1']).pk}/").status_code == 404


def test_hr_and_payroll_see_all_approved_payslips(org):
    october = approved(org, OCT)
    generate(org)
    for role in ("hr", "payroll"):
        data = client_for(org[role]).get(PAYSLIPS).data
        assert data["count"] == 6
        assert {p["period"] for p in data["results"]} == {october.pk}


def test_latest_own_payslip_tile(org):
    approved(org, OCT)
    november = approved(org, NOV)
    data = client_for(org["e1"]).get(PAYSLIPS, {"page_size": 1}).data
    assert data["count"] == 2
    assert data["results"][0]["period"] == november.pk


@pytest.mark.parametrize("role", ["m1", "e1"])
def test_hiring_manager_and_employee_cannot_use_periods_or_inputs(org, role):
    period = generate(org)
    item = input_of(period, org["e1"])
    client = client_for(org[role])
    for method, url, body in (
        ("get", PERIODS, None),
        ("get", f"{PERIODS}{period.pk}/", None),
        ("post", PERIODS, {"month": "2026-10"}),
        ("post", f"{PERIODS}{period.pk}/submit/", None),
        ("post", f"{PERIODS}{period.pk}/approve/", None),
        ("get", f"{PERIODS}{period.pk}/export/", None),
        ("get", INPUTS, None),
        ("get", f"{INPUTS}{item.pk}/", None),
        ("patch", f"{INPUTS}{item.pk}/", {"allowances": "1"}),
    ):
        res = getattr(client, method)(url, body, format="json")
        assert res.status_code == 403, (role, method, url)


def test_hiring_manager_sees_only_own_approved_payslips(org):
    """D-45 (D-12/D-32): a Hiring Manager is an employee too — own payslips 200, anyone else's
    (their own team member included) 404, drafts 404."""
    october = approved(org, OCT)
    november = generate(org)
    client = client_for(org["m1"])
    listed = client.get(PAYSLIPS).data
    assert [(p["period"], p["employee"]) for p in listed["results"]] == [(october.pk, org["m1"].pk)]
    assert client.get(f"{PAYSLIPS}{input_of(october, org['m1']).pk}/").status_code == 200
    assert client.get(f"{PAYSLIPS}{input_of(october, org['e1']).pk}/").status_code == 404  # own team member
    assert client.get(f"{PAYSLIPS}{input_of(october, org['e2']).pk}/").status_code == 404
    assert client.get(f"{PAYSLIPS}{input_of(november, org['m1']).pk}/").status_code == 404  # draft


@pytest.mark.parametrize("viewer, other", [("e1", "e2"), ("m2", "e2"), ("m1", "hr")])
def test_another_persons_payslip_is_404_for_non_payroll_roles(org, viewer, other):
    october = approved(org, OCT)
    assert client_for(org[viewer]).get(f"{PAYSLIPS}{input_of(october, org[other]).pk}/").status_code == 404


def test_anonymous_is_401(db, api_client):
    for url in (PERIODS, INPUTS, PAYSLIPS):
        assert api_client.get(url).status_code == 401


def test_password_change_gate_applies(org):
    user = org["payroll"].user
    user.must_change_password = True
    user.save(update_fields=["must_change_password"])
    res = client_for(org["payroll"]).get(PERIODS)
    assert res.status_code == 403
    assert error_code(res) == "password_change_required"


# --- filters, search, dashboards ---------------------------------------------------------------


def test_period_filters_by_status_and_year(org):
    approved(org, OCT)
    november = generate(org)
    services.submit(november, org["payroll"].user)
    generate(org, date(2025, 12, 1))
    hr = client_for(org["hr"])
    in_review = hr.get(PERIODS, {"status": "in_review"}).data
    assert in_review["count"] == 1 and in_review["results"][0]["id"] == november.pk  # HR dashboard tile
    assert hr.get(PERIODS, {"year": 2025}).data["count"] == 1
    assert hr.get(PERIODS, {"year": 2026}).data["count"] == 2
    assert [p["label"] for p in hr.get(PERIODS).data["results"]] == ["2026-11", "2026-10", "2025-12"]


def test_input_filters_and_search(org):
    period = generate(org)
    generate(org, OCT)
    payroll = client_for(org["payroll"])
    assert payroll.get(INPUTS, {"period": period.pk}).data["count"] == 6
    by_employee = payroll.get(INPUTS, {"employee": org["e1"].pk}).data
    assert by_employee["count"] == 2
    by_department = payroll.get(INPUTS, {"period": period.pk, "department_name": org["e1"].department.name}).data
    assert [i["employee"] for i in by_department["results"]] == [org["e1"].pk]
    by_no = payroll.get(INPUTS, {"period": period.pk, "search": org["e2"].employee_no}).data
    assert [i["employee"] for i in by_no["results"]] == [org["e2"].pk]
    by_name = payroll.get(INPUTS, {"period": period.pk, "search": org["e2"].user.full_name}).data
    assert org["e2"].pk in [i["employee"] for i in by_name["results"]]


def test_department_filter_uses_the_snapshot(org):
    """D-42: after a move, the approved October period is still found under the old department."""
    e1 = org["e1"]
    old_department = e1.department.name
    october = approved(org, OCT)
    new_department = Department.objects.create(company=default_company(), name="Moved To")
    Employee.objects.filter(pk=e1.pk).update(department=new_department)
    payroll = client_for(org["payroll"])
    old = payroll.get(INPUTS, {"period": october.pk, "department_name": old_department.upper()}).data
    assert [i["employee"] for i in old["results"]] == [e1.pk]
    assert payroll.get(INPUTS, {"period": october.pk, "department_name": "Moved To"}).data["count"] == 0


# --- export ------------------------------------------------------------------------------------


def test_export_csv_is_audited_and_safe(org):
    period = generate(org)
    services.update_input(input_of(period, org["e1"]), org["payroll"].user, {"note": "=HYPERLINK(\"x\")"})
    for role in ("hr", "payroll"):
        res = client_for(org[role]).get(f"{PERIODS}{period.pk}/export/")
        assert res.status_code == 200
        assert res["Content-Type"].startswith("text/csv")
        assert 'filename="payroll-2026-11.csv"' in res["Content-Disposition"]
        # D-46: UTF-8 BOM first so Excel opens it as UTF-8; exactly one, then the header.
        assert res.content.startswith(b"\xef\xbb\xbfperiod,")
        rows = list(csv.reader(io.StringIO(res.content.decode("utf-8-sig"))))
        assert rows[0][:3] == ["period", "employee_no", "employee_name"]
        assert len(rows) == 7
        notes = [row[-1] for row in rows[1:]]
        assert "'=HYPERLINK(\"x\")" in notes
    logs = AuditLog.objects.filter(action="payrollperiod.exported", entity_id=str(period.pk))
    assert logs.count() == 2
    assert logs.first().changes == {"rows": 6, "status": "draft"}


def test_export_csv_keeps_non_ascii_names_for_excel(org):
    period = generate(org)
    org["e1"].user.full_name = "Zoë Müller — Ñúñez"
    org["e1"].user.save(update_fields=["full_name"])
    services.recalculate(period, org["payroll"].user)
    res = client_for(org["hr"]).get(f"{PERIODS}{period.pk}/export/")
    assert res.content.count(b"\xef\xbb\xbf") == 1
    assert "Zoë Müller — Ñúñez" in res.content.decode("utf-8-sig")


# --- D-46: tax rate exposed read-only for the edit preview ------------------------------------


def test_period_exposes_the_server_tax_rate(org, settings):
    period = generate(org)
    client = client_for(org["payroll"])
    assert client.get(f"{PERIODS}{period.pk}/").data["tax_rate"] == "0.05"
    settings.PAYROLL_TAX_RATE = Decimal("0.10")
    assert client.get(f"{PERIODS}{period.pk}/").data["tax_rate"] == "0.10"
    assert client.get(PERIODS).data["results"][0]["tax_rate"] == "0.10"


def test_tax_rate_is_read_only(org):
    period = generate(org)
    res = client_for(org["payroll"]).patch(f"{PERIODS}{period.pk}/", {"tax_rate": "0.50"}, format="json")
    assert res.status_code == 405


# --- BR-36: nothing sensitive in the audit -------------------------------------------------------


def test_payroll_audit_entries_hold_no_secrets(org):
    period = approved(org)
    services.export_csv(period, org["hr"].user)
    for log in AuditLog.objects.filter(entity__in=["PayrollPeriod", "PayrollInput"]):
        text = str(log.changes).lower()
        assert "password" not in text and "token" not in text


# --- seed ----------------------------------------------------------------------------------------


def test_seed_creates_locked_october_and_draft_november_idempotently():
    call_command("seed_demo", stdout=io.StringIO())
    omni = Company.objects.get(slug="omniteckno")
    october = PayrollPeriod.objects.get(company=omni, month=OCT)
    november = PayrollPeriod.objects.get(company=omni, month=NOV)
    assert october.status == PayrollStatus.APPROVED
    assert october.prepared_by.email == "payroll@omnihr.demo"
    assert october.approved_by.email == "hr@omnihr.demo"
    assert november.status == PayrollStatus.DRAFT
    assert november.inputs.get(employee__user__email="employee@omnihr.demo").allowances == Decimal("100.00")
    assert october.inputs.exists()
    stamp = (october.updated_at, sorted(october.inputs.values_list("updated_at", flat=True)))
    assert PayrollPeriod.objects.filter(company__slug="horizon", month=NOV, status=PayrollStatus.DRAFT).exists()

    call_command("seed_demo", stdout=io.StringIO())
    october.refresh_from_db()
    assert (october.updated_at, sorted(october.inputs.values_list("updated_at", flat=True))) == stamp
    assert PayrollPeriod.objects.filter(company=omni).count() == 2
