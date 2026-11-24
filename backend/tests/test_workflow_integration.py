"""T-38 — the whole OmniHR workflow end to end through the API (SPEC §9 Integration, all BRs):
1 job → 2 apply → 3 interview → 4 offer → 5 employee + onboarding → 6 leave & attendance →
7 payroll, then F11 review, F12 offboarding and X02 reports on the same data.

Business today is frozen at Tue 24 Nov 2026 in every module that reads it (work week Sat–Thu,
D-08). Clock and interview times use the real clock; only their dates matter here."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.employees.models import Employee
from apps.leave.models import LeaveBalance, LeaveLedger, LedgerKind
from apps.recruitment import services as recruitment_services
from apps.recruitment.models import Interview
from apps.recruitment.seed import dummy_pdf

from .conftest import login
from .factories import DepartmentFactory, UserFactory, default_company
from .leave_helpers import TODAY, frozen_calendar, leave_types  # noqa: F401 (autouse fixture)

pytestmark = pytest.mark.django_db

API = "/api/v1"
NEW_PASSWORD = "N3w!Secure-Passw0rd"


@pytest.fixture(autouse=True)
def frozen_recruitment(monkeypatch):
    monkeypatch.setattr(recruitment_services, "business_today", lambda: TODAY)


def signed_in(user, password=None) -> APIClient:
    client = APIClient()
    res = login(client, user, password) if password else login(client, user)
    assert res.status_code == 200, res.content
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['access']}")
    return client


def ok(res, code=200):
    assert res.status_code == code, res.content
    return res.data


def test_T38_full_workflow_end_to_end():
    company = default_company()
    leave_types(company)  # Annual 21, Sick 10, Unpaid (D-33 grants on hire)
    hr_user = UserFactory(company=company, role=Role.HR_ADMIN)
    hm_user = UserFactory(company=company, role=Role.HIRING_MANAGER)
    payroll_user = UserFactory(company=company, role=Role.PAYROLL_OFFICER)
    hr, hm, payroll = signed_in(hr_user), signed_in(hm_user), signed_in(payroll_user)
    department = DepartmentFactory(company=company, name="Engineering")

    # 1. Job: HM creates and submits; HR approves → open (BR-01…BR-03).
    job = ok(hm.post(f"{API}/jobs/", {
        "title": "QA Engineer", "description": "Fictional.", "department": department.pk, "headcount": 1,
        "salary_min": "1000.00", "salary_max": "1500.00", "closes_on": str(TODAY + timedelta(days=14)),
    }, format="json"), 201)  # fmt: skip
    ok(hm.post(f"{API}/jobs/{job['id']}/submit/"))
    assert ok(hr.post(f"{API}/jobs/{job['id']}/approve/"))["status"] == "open"

    # 2. Public application with a PDF CV (BR-04…BR-06) → screening.
    cv = SimpleUploadedFile("cv.pdf", dummy_pdf("QA"), content_type="application/pdf")
    application = ok(APIClient().post(
        f"{API}/public/companies/{company.slug}/applications/",
        {"job": job["id"], "full_name": "Neema Wanjiru", "email": "neema@example.com", "cv": cv},
        format="multipart",
    ), 201)  # fmt: skip
    app_id = application["id"]
    ok(hr.post(f"{API}/applications/{app_id}/transition/", {"to": "screening"}, format="json"))

    # 3. Score, schedule and complete the interview (BR-07, BR-08, D-26).
    ok(hm.post(f"{API}/applications/{app_id}/scores/", {"skills": 5, "experience": 4, "culture": 5}, format="json"), 201)
    interview = ok(hm.post(f"{API}/interviews/", {
        "application": app_id, "interviewer": hm_user.pk,
        "scheduled_at": (timezone.now() + timedelta(days=1)).isoformat(), "duration_min": 45,
    }, format="json"), 201)  # fmt: skip
    Interview.objects.filter(pk=interview["id"]).update(scheduled_at=timezone.now() - timedelta(minutes=5))
    ok(hm.post(f"{API}/interviews/{interview['id']}/complete/", {"feedback": "Strong", "rating": 5}, format="json"))

    # 4. Offer: create → submit → approve → send → accept → hired, employee created (BR-09…BR-14).
    offer = ok(hr.post(f"{API}/offers/", {"application": app_id, "salary": "1300.00", "start_date": str(TODAY)}, format="json"), 201)
    for action in ("submit", "approve", "send"):
        ok(hr.post(f"{API}/offers/{offer['id']}/{action}/"))
    accepted = ok(hr.post(f"{API}/offers/{offer['id']}/accept/"))
    assert accepted["status"] == "accepted"
    assert ok(hr.post(f"{API}/offers/{offer['id']}/accept/"))["status"] == "accepted"  # idempotent (BR-11)
    assert ok(hr.get(f"{API}/applications/{app_id}/"))["status"] == "hired"
    assert ok(hr.get(f"{API}/jobs/{job['id']}/"))["status"] == "closed"  # BR-13
    employee = Employee.objects.select_related("user").get(offer_id=offer["id"])
    assert (employee.status, employee.hire_date, employee.base_salary) == ("onboarding", TODAY, Decimal("1300.00"))

    # 5. The new employee signs in, must change the temporary password (BR-34), then HR finishes
    #    onboarding → active (BR-15).
    me = signed_in(employee.user, accepted["temp_password"])
    assert me.get(f"{API}/leave-requests/").status_code == 403  # password_change_required
    changed = ok(me.post(f"{API}/auth/change-password/", {
        "current_password": accepted["temp_password"], "new_password": NEW_PASSWORD,
    }, format="json"))  # fmt: skip
    me.credentials(HTTP_AUTHORIZATION=f"Bearer {changed['access']}")
    tasks = ok(hr.get(f"{API}/onboarding-tasks/", {"employee": employee.pk, "page_size": 50}))["results"]
    assert len(tasks) == 6
    for task in tasks:
        ok(hr.post(f"{API}/onboarding-tasks/{task['id']}/complete/"))
    employee.refresh_from_db()
    assert employee.status == "active"

    # 6. Leave: request → approve (balance −2, ledger) and attendance clock-in/out (BR-17…BR-23).
    annual = LeaveBalance.objects.get(employee=employee, leave_type__name="Annual", year=2026)
    assert annual.entitled == Decimal("3.5")  # 21 × 2 months ÷ 12 → nearest 0.5
    leave = ok(me.post(f"{API}/leave-requests/", {
        "leave_type": annual.leave_type_id, "start_date": "2026-12-01", "end_date": "2026-12-02",
    }, format="json"), 201)  # fmt: skip
    assert leave["days"] == "2.0"
    assert ok(hr.post(f"{API}/leave-requests/{leave['id']}/approve/", {}, format="json"))["status"] == "approved"
    annual.refresh_from_db()
    assert (annual.used, annual.pending) == (Decimal("2.0"), Decimal("0.0"))
    ok(me.post(f"{API}/attendance/clock-in/"), 201)
    ok(me.post(f"{API}/attendance/clock-out/"))

    # 7. Payroll: generate → submit → HR approves → locked; the employee sees the payslip (BR-26…BR-30).
    period = ok(payroll.post(f"{API}/payroll-periods/", {"month": "2026-11"}, format="json"), 201)
    ok(payroll.post(f"{API}/payroll-periods/{period['id']}/submit/"))
    assert hr.post(f"{API}/payroll-periods/{period['id']}/approve/").status_code == 200
    inputs = ok(hr.get(f"{API}/payroll-inputs/", {"period": period["id"]}))["results"]
    mine = next(i for i in inputs if i["employee"] == employee.pk)
    assert (mine["working_days"], mine["days_worked"]) == (26, 6)  # 24–30 Nov minus Fri 27
    edit = payroll.patch(f"{API}/payroll-inputs/{mine['id']}/", {"allowances": "1.00"}, format="json")
    assert (edit.status_code, edit.json()["error"]["code"]) == (409, "payroll_locked")  # BR-29
    slips = ok(me.get(f"{API}/payslips/"))["results"]
    assert [s["employee"] for s in slips] == [employee.pk]
    assert slips[0]["net"] == mine["net"]

    # F11: HR reviews the employee; the employee acknowledges (BR-31).
    review = ok(hr.post(f"{API}/reviews/", {
        "employee": employee.pk, "period": "2026-H2", "quality": 4, "delivery": 4, "teamwork": 5, "communication": 4,
    }, format="json"), 201)  # fmt: skip
    assert me.get(f"{API}/reviews/{review['id']}/").status_code == 404  # draft hidden
    ok(hr.post(f"{API}/reviews/{review['id']}/submit/"))
    acknowledged = ok(me.post(f"{API}/reviews/{review['id']}/acknowledge/", {"comment": "Thank you"}, format="json"))
    assert (acknowledged["status"], acknowledged["overall"]) == ("acknowledged", "4.25")

    # X02: reports read the same data live (BR-35).
    summary = ok(hr.get(f"{API}/reports/summary/"))
    assert summary["employees"]["active"] == 1
    assert summary["leave"]["days_taken"] == "2.0"
    assert ok(hr.get(f"{API}/reports/recruitment/"))["totals"]["hired"] == 1
    report = ok(payroll.get(f"{API}/reports/payroll/"))
    assert [m["month"] for m in report["months"]] == ["2026-11"]
    assert report["ytd"]["net"] == str(sum(Decimal(i["net"]) for i in inputs))
    assert me.get(f"{API}/reports/summary/").status_code == 403

    # F12: offboarding — initiate (last day today), checklist, complete → terminated (BR-32).
    offboarding = ok(hr.post(f"{API}/offboardings/", {
        "employee": employee.pk, "last_day": str(TODAY), "reason": "resignation",
    }, format="json"), 201)  # fmt: skip
    early = hr.post(f"{API}/offboardings/{offboarding['id']}/complete/")
    assert early.json()["error"]["code"] == "checklist_incomplete"
    for key in ("equipment", "access", "handover", "exit_interview", "final_settlement"):
        ok(hr.post(f"{API}/offboardings/{offboarding['id']}/checklist/{key}/complete/"))
    done = ok(hr.post(f"{API}/offboardings/{offboarding['id']}/complete/"))
    assert (done["status"], done["employee_status"]) == ("completed", "terminated")

    # The December leave was after the last day: cancelled and restored (D-51); the user is locked out.
    assert ok(hr.get(f"{API}/leave-requests/{leave['id']}/"))["status"] == "cancelled"
    annual.refresh_from_db()
    assert annual.used == Decimal("0.0")
    assert LeaveLedger.objects.filter(request_id=leave["id"], kind=LedgerKind.RESTORE).exists()
    assert login(APIClient(), employee.user, NEW_PASSWORD).status_code == 401
    assert me.get(f"{API}/me/").status_code == 401

    # T-31: December payroll no longer includes them; records are all kept.
    december = ok(payroll.post(f"{API}/payroll-periods/", {"month": "2026-12"}, format="json"), 201)
    december_inputs = ok(payroll.get(f"{API}/payroll-inputs/", {"period": december["id"]}))["results"]
    assert employee.pk not in {i["employee"] for i in december_inputs}
    assert ok(hr.get(f"{API}/employees/{employee.pk}/"))["status"] == "terminated"
    assert ok(hr.get(f"{API}/reports/headcount/"))["totals"] == {"hires": 1, "exits": 1}
    assert ok(hr.get(f"{API}/reviews/{review['id']}/"))["status"] == "acknowledged"
