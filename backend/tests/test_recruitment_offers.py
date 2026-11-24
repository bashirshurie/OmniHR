"""F05 offers: BR-09…BR-13, D-20…D-22, the accept_offer contract for S2, T-10, T-11 (idempotency
part), T-12, T-39, T-40, plus the full recruitment workflow (steps 1–4) through the API."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.audit.models import AuditLog
from apps.recruitment import services
from apps.recruitment.models import (
    Application,
    ApplicationStatus,
    Interview,
    InterviewStatus,
    JobStatus,
    Offer,
    OfferStatus,
)
from apps.recruitment.seed import dummy_pdf

from .factories import (
    ApplicationFactory,
    CompanyFactory,
    DepartmentFactory,
    InterviewFactory,
    JobFactory,
    OfferFactory,
    default_company,
)

pytestmark = pytest.mark.django_db

OFFERS = "/api/v1/offers/"


def offer_url(offer, action=""):
    return f"{OFFERS}{offer.pk}/{action + '/' if action else ''}"


def ready_application(**kwargs):
    """An application in `interview` with one completed interview (BR-09 satisfied)."""
    application = ApplicationFactory(status=ApplicationStatus.INTERVIEW, **kwargs)
    InterviewFactory(application=application, status=InterviewStatus.COMPLETED, rating=4)
    return application


def sent_offer(expires_in=timedelta(days=7), **kwargs):
    now = timezone.now()
    application = kwargs.pop("application", None) or ready_application()
    application.status = ApplicationStatus.OFFERED
    application.save()
    return OfferFactory(
        application=application,
        status=OfferStatus.SENT,
        sent_at=now - timedelta(days=7) + expires_in,
        expires_at=now + expires_in,
        **kwargs,
    )


def create(client, application, salary="1500.00", start_date=None):
    start_date = start_date or timezone.localdate() + timedelta(days=30)
    data = {"application": application.pk, "salary": salary, "start_date": start_date.isoformat()}
    return client.post(OFFERS, data, format="json")


@pytest.fixture
def hr(auth_client):
    return auth_client(Role.HR_ADMIN)


# --- create (BR-09) ----------------------------------------------------------------------------------


def test_hr_creates_draft_offer(hr):
    client, user = hr
    application = ready_application()
    res = create(client, application, salary="1500.00")
    assert res.status_code == 201, res.content
    assert res.data["status"] == "draft"
    assert res.data["is_expired"] is False
    offer = Offer.objects.get()
    assert (offer.application, offer.salary, offer.created_by) == (application, Decimal("1500.00"), user)
    assert AuditLog.objects.filter(entity="Offer", action="offer.created").exists()


def test_T10_offer_without_completed_interview_is_409(hr):
    client, _ = hr
    application = ApplicationFactory(status=ApplicationStatus.INTERVIEW)
    InterviewFactory(application=application)  # scheduled, not completed
    res = create(client, application)
    assert res.status_code == 409
    assert res.data["error"]["code"] == "offer_not_allowed"
    assert not Offer.objects.exists()


@pytest.mark.parametrize("status", [ApplicationStatus.SCREENING, ApplicationStatus.APPLIED, ApplicationStatus.REJECTED])
def test_offer_needs_application_in_interview_stage(hr, status):
    client, _ = hr
    application = ready_application()
    Application.objects.filter(pk=application.pk).update(status=status)
    res = create(client, application)
    assert res.status_code == 409
    assert res.data["error"]["code"] == "offer_not_allowed"


def test_only_one_offer_per_application(hr):
    client, _ = hr
    application = ready_application()
    assert create(client, application).status_code == 201
    res = create(client, application)
    assert res.status_code == 409
    assert res.data["error"]["code"] == "offer_not_allowed"
    assert Offer.objects.count() == 1


@pytest.mark.parametrize("salary", ["999.99", "2000.01"])
def test_salary_outside_job_range_is_offer_not_allowed(hr, salary):
    client, _ = hr
    application = ready_application()  # job range 1000–2000
    res = create(client, application, salary=salary)
    assert res.status_code == 409
    assert res.data["error"]["code"] == "offer_not_allowed"
    assert "salary" in res.data["error"]["fields"]


@pytest.mark.parametrize("salary", ["1000.00", "2000.00"])
def test_salary_on_range_bounds_is_allowed(hr, salary):
    client, _ = hr
    assert create(client, ready_application(), salary=salary).status_code == 201


def test_start_date_in_the_past_is_a_field_error(hr):
    client, _ = hr
    res = create(client, ready_application(), start_date=timezone.localdate() - timedelta(days=1))
    assert res.status_code == 400
    assert "start_date" in res.data["error"]["fields"]


# --- edit draft (D-20) -------------------------------------------------------------------------------


def test_D20_draft_offer_can_be_edited_salary_rechecked(hr):
    client, _ = hr
    offer = OfferFactory(application=ready_application())
    res = client.patch(offer_url(offer), {"salary": "1800.00", "status": "approved"}, format="json")
    assert res.status_code == 200, res.content
    assert (res.data["salary"], res.data["status"]) == ("1800.00", "draft")  # status not writable

    res = client.patch(offer_url(offer), {"salary": "5000.00"}, format="json")
    assert res.status_code == 409
    assert res.data["error"]["code"] == "offer_not_allowed"
    assert AuditLog.objects.filter(entity="Offer", action="offer.updated").count() == 1


def test_D20_offer_cannot_be_edited_after_submit_or_deleted(hr):
    client, _ = hr
    offer = OfferFactory(application=ready_application(), status=OfferStatus.PENDING_APPROVAL)
    res = client.patch(offer_url(offer), {"salary": "1100.00"}, format="json")
    assert res.status_code == 409
    assert res.data["error"]["code"] == "invalid_transition"
    assert client.delete(offer_url(offer)).status_code == 405


# --- submit / approve / send (BR-10) -----------------------------------------------------------------


def test_submit_approve_send_sets_expiry_and_moves_application(hr):
    client, user = hr
    offer = OfferFactory(application=ready_application())

    assert client.post(offer_url(offer, "submit")).data["status"] == "pending_approval"
    approved = client.post(offer_url(offer, "approve"))
    assert approved.data["status"] == "approved"
    assert approved.data["approved_by"] == user.pk

    before = timezone.now()
    res = client.post(offer_url(offer, "send"))
    assert res.status_code == 200, res.content
    offer.refresh_from_db()
    assert offer.status == OfferStatus.SENT
    assert before <= offer.sent_at <= timezone.now()
    assert offer.expires_at == offer.sent_at + timedelta(days=7)
    offer.application.refresh_from_db()
    assert offer.application.status == ApplicationStatus.OFFERED


def test_BR10_offer_cannot_be_sent_without_approval(hr):
    client, _ = hr
    for status in (OfferStatus.DRAFT, OfferStatus.PENDING_APPROVAL):
        offer = OfferFactory(application=ready_application(), status=status)
        res = client.post(offer_url(offer, "send"))
        assert res.status_code == 409
        assert res.data["error"]["code"] == "invalid_transition"
        offer.application.refresh_from_db()
        assert offer.application.status == ApplicationStatus.INTERVIEW


def test_D22_same_hr_user_may_submit_and_approve(hr):
    """Known limitation (SPEC §1): no second approver in the MVP."""
    client, user = hr
    offer = OfferFactory(application=ready_application())
    client.post(offer_url(offer, "submit"))
    assert client.post(offer_url(offer, "approve")).status_code == 200


# --- accept (BR-11, BR-13, S2 contract) --------------------------------------------------------------


def test_accept_hires_and_closes_filled_job(hr):
    client, _ = hr
    offer = sent_offer()
    res = client.post(offer_url(offer, "accept"))
    assert res.status_code == 200, res.content
    assert res.data["status"] == "accepted"
    assert res.data["responded_at"] is not None

    application = Application.objects.select_related("job").get(pk=offer.application_id)
    assert application.status == ApplicationStatus.HIRED
    assert application.job.status == JobStatus.CLOSED  # BR-13: headcount 1 reached
    assert AuditLog.objects.filter(action="job.closed", changes__reason="filled").exists()
    assert AuditLog.objects.filter(action="offer.on_accepted", entity_id=str(offer.pk)).count() == 1


def test_BR13_job_stays_open_until_headcount_reached(hr):
    client, _ = hr
    job = JobFactory(headcount=2)
    first = sent_offer(application=ready_application(job=job))
    second = sent_offer(application=ready_application(job=job))

    client.post(offer_url(first, "accept"))
    job.refresh_from_db()
    assert job.status == JobStatus.OPEN
    client.post(offer_url(second, "accept"))
    job.refresh_from_db()
    assert job.status == JobStatus.CLOSED


def test_T11_second_accept_returns_same_result_without_side_effects(hr):
    client, _ = hr
    offer = sent_offer()
    first = client.post(offer_url(offer, "accept"))
    audit_count = AuditLog.objects.count()

    second = client.post(offer_url(offer, "accept"))
    assert second.status_code == 200
    assert first.data["temp_password"] and second.data["temp_password"] is None  # once only (S2)
    strip = lambda data: {k: v for k, v in data.items() if k != "temp_password"}  # noqa: E731
    assert strip(second.data) == strip(first.data)
    assert AuditLog.objects.count() == audit_count  # nothing written the second time
    assert Application.objects.filter(status=ApplicationStatus.HIRED).count() == 1


def test_accept_result_contract(hr):
    _, user = hr
    offer = sent_offer()
    result = services.accept_offer(offer.pk, user)
    assert isinstance(result, services.AcceptResult)
    assert (result.offer.pk, result.application.pk) == (offer.pk, offer.application_id)
    assert result.employee.offer_id == offer.pk and result.temp_password  # S2 (BR-14)
    again = services.accept_offer(offer.pk, user)
    assert (again.offer.pk, again.application.pk, again.employee) == (
        offer.pk, offer.application_id, result.employee
    )
    assert again.temp_password is None


def test_accept_rolls_back_everything_when_on_offer_accepted_fails(hr, monkeypatch):
    _, user = hr
    offer = sent_offer()  # headcount 1: a successful accept would also close the job
    audit_count = AuditLog.objects.count()

    def boom(offer, actor):
        raise RuntimeError("S2 hook failed")

    monkeypatch.setattr(services, "on_offer_accepted", boom)
    with pytest.raises(RuntimeError):
        services.accept_offer(offer.pk, user)

    offer.refresh_from_db()
    application = Application.objects.select_related("job").get(pk=offer.application_id)
    assert (offer.status, offer.responded_at) == (OfferStatus.SENT, None)
    assert application.status == ApplicationStatus.OFFERED
    assert application.job.status == JobStatus.OPEN
    assert AuditLog.objects.count() == audit_count


@pytest.mark.parametrize(
    "status", [OfferStatus.DRAFT, OfferStatus.PENDING_APPROVAL, OfferStatus.APPROVED, OfferStatus.DECLINED, OfferStatus.EXPIRED]
)
def test_BR11_accept_from_non_sent_status_is_invalid_transition(hr, status):
    client, _ = hr
    offer = OfferFactory(application=ready_application(), status=status)
    res = client.post(offer_url(offer, "accept"))
    assert res.status_code == 409
    assert res.data["error"]["code"] == "invalid_transition"


# --- expiry (BR-10, D-21) ----------------------------------------------------------------------------


def test_T12_accept_after_expiry_is_409_and_marks_expired(hr):
    client, _ = hr
    offer = sent_offer(expires_in=timedelta(minutes=-1))
    assert client.get(offer_url(offer)).data["is_expired"] is True

    res = client.post(offer_url(offer, "accept"))
    assert res.status_code == 409
    assert res.data["error"]["code"] == "offer_expired"

    offer.refresh_from_db()
    application = Application.objects.select_related("job").get(pk=offer.application_id)
    assert offer.status == OfferStatus.EXPIRED  # committed despite the error
    assert (application.status, application.rejected_reason) == (ApplicationStatus.REJECTED, "offer_expired")
    assert application.job.status == JobStatus.OPEN
    assert client.get(offer_url(offer)).data["is_expired"] is False  # no longer `sent`

    again = client.post(offer_url(offer, "accept"))
    assert again.status_code == 409
    assert again.data["error"]["code"] == "invalid_transition"


def test_decline_after_expiry_is_offer_expired(hr):
    client, _ = hr
    offer = sent_offer(expires_in=timedelta(minutes=-1))
    res = client.post(offer_url(offer, "decline"))
    assert res.status_code == 409
    assert res.data["error"]["code"] == "offer_expired"
    offer.refresh_from_db()
    assert offer.status == OfferStatus.EXPIRED


def test_D21_expire_offers_command(hr):
    due = sent_offer(expires_in=timedelta(hours=-2))
    fresh = sent_offer()
    approved = OfferFactory(application=ready_application(), status=OfferStatus.APPROVED)

    call_command("expire_offers")
    for offer in (due, fresh, approved):
        offer.refresh_from_db()
    assert (due.status, fresh.status, approved.status) == (OfferStatus.EXPIRED, OfferStatus.SENT, OfferStatus.APPROVED)
    due.application.refresh_from_db()
    assert (due.application.status, due.application.rejected_reason) == (ApplicationStatus.REJECTED, "offer_expired")
    assert AuditLog.objects.filter(action="offer.expired", entity_id=str(due.pk), actor=None).exists()
    assert services.expire_due_offers() == 0  # idempotent


# --- decline (BR-12) ---------------------------------------------------------------------------------


def test_BR12_decline_rejects_application_and_job_stays_open(hr):
    client, _ = hr
    offer = sent_offer()
    res = client.post(offer_url(offer, "decline"))
    assert res.status_code == 200, res.content
    assert res.data["status"] == "declined"

    application = Application.objects.select_related("job").get(pk=offer.application_id)
    assert (application.status, application.rejected_reason) == (ApplicationStatus.REJECTED, "offer_declined")
    assert application.job.status == JobStatus.OPEN
    assert client.post(offer_url(offer, "accept")).data["error"]["code"] == "invalid_transition"


# --- letter (D-10) -----------------------------------------------------------------------------------


def test_offer_letter_contains_print_view_fields(hr):
    client, _ = hr
    offer = sent_offer()
    res = client.get(offer_url(offer, "letter"))
    assert res.status_code == 200
    application = offer.application
    assert res.data["company_name"] == default_company().name
    assert res.data["candidate_name"] == application.candidate.full_name
    assert res.data["job_title"] == application.job.title
    assert res.data["department"] == application.job.department.name
    assert res.data["salary"] == "1500.00"
    assert res.data["start_date"] == offer.start_date.isoformat()
    assert res.data["expires_at"] is not None


# --- permissions (BR-33, BR-37) ----------------------------------------------------------------------


def test_hiring_manager_reads_own_job_offers_only_and_cannot_act(auth_client):
    client, hm = auth_client(Role.HIRING_MANAGER)
    own = sent_offer(application=ready_application(job=JobFactory(hiring_manager=hm)))
    other = sent_offer()

    assert {r["id"] for r in client.get(OFFERS).data["results"]} == {own.pk}
    assert client.get(offer_url(own)).status_code == 200
    assert client.get(offer_url(own, "letter")).status_code == 200
    assert client.get(offer_url(other)).status_code == 404
    for action in ("submit", "approve", "send", "accept", "decline"):
        assert client.post(offer_url(own, action)).status_code == 403, action
    assert create(client, ready_application(job=JobFactory(hiring_manager=hm))).status_code == 403


@pytest.mark.parametrize("role", [Role.EMPLOYEE, Role.PAYROLL_OFFICER])
def test_other_roles_get_403_on_offers(auth_client, role):
    client, _ = auth_client(role)
    assert client.get(OFFERS).status_code == 403


def test_T39_other_company_offers_are_invisible_and_404(auth_client):
    horizon = CompanyFactory(slug="horizon", name="Horizon Logistics")
    client, _ = auth_client(Role.HR_ADMIN, company=horizon)
    omni = sent_offer()
    assert client.get(OFFERS).data["count"] == 0
    assert client.get(offer_url(omni)).status_code == 404
    assert client.get(offer_url(omni, "letter")).status_code == 404
    assert client.patch(offer_url(omni), {"salary": "1200.00"}, format="json").status_code == 404
    for action in ("submit", "approve", "send", "accept", "decline"):
        assert client.post(offer_url(omni, action)).status_code == 404, action
    omni.refresh_from_db()
    assert omni.status == OfferStatus.SENT


def test_T40_offer_for_another_company_application_is_400(auth_client):
    horizon = CompanyFactory(slug="horizon", name="Horizon Logistics")
    client, _ = auth_client(Role.HR_ADMIN, company=horizon)
    res = create(client, ready_application())
    assert res.status_code == 400
    assert "application" in res.data["error"]["fields"]


# --- full workflow, steps 1–4 (what the Swagger walkthrough does) ------------------------------------


def test_workflow_job_to_hired_through_the_api(auth_client):
    hr, _ = auth_client(Role.HR_ADMIN)
    hm, hm_user = auth_client(Role.HIRING_MANAGER)
    anon = APIClient()
    company = default_company()
    department = DepartmentFactory(company=company)

    # 1. HM creates a job, submits it; HR approves it.
    job = hm.post(
        "/api/v1/jobs/",
        {
            "title": "QA Engineer",
            "description": "Fictional.",
            "department": department.pk,
            "headcount": 1,
            "salary_min": "1200.00",
            "salary_max": "1800.00",
            "closes_on": (timezone.localdate() + timedelta(days=14)).isoformat(),
        },
        format="json",
    ).data
    assert hm.post(f"/api/v1/jobs/{job['id']}/submit/").status_code == 200
    assert hr.post(f"/api/v1/jobs/{job['id']}/approve/").data["status"] == "open"

    # 2. A candidate applies on the public careers page; HR moves it to screening.
    cv = SimpleUploadedFile("cv.pdf", dummy_pdf("QA"), content_type="application/pdf")
    applied = anon.post(
        f"/api/v1/public/companies/{company.slug}/applications/",
        {"job": job["id"], "full_name": "Asha Noor", "email": "asha@example.com", "cv": cv},
        format="multipart",
    )
    assert applied.status_code == 201, applied.content
    app_id = applied.data["id"]
    move = hr.post(f"/api/v1/applications/{app_id}/transition/", {"to": "screening"}, format="json")
    assert move.data["status"] == "screening"

    # 3. HM scores, schedules (→ interview) and completes the interview.
    score = {"skills": 5, "experience": 4, "culture": 4}
    assert hm.post(f"/api/v1/applications/{app_id}/scores/", score, format="json").status_code == 201
    interview = hm.post(
        "/api/v1/interviews/",
        {
            "application": app_id,
            "interviewer": hm_user.pk,
            "scheduled_at": (timezone.now() + timedelta(days=1)).isoformat(),
            "duration_min": 45,
        },
        format="json",
    )
    assert interview.status_code == 201, interview.content
    assert hr.get(f"/api/v1/applications/{app_id}/").data["status"] == "interview"
    early = hm.post(
        f"/api/v1/interviews/{interview.data['id']}/complete/", {"feedback": "x", "rating": 5}, format="json"
    )
    assert early.data["error"]["code"] == "interview_not_started"  # D-26
    # The interview time arrives (scheduling only accepts future times, so move it in the DB).
    Interview.objects.filter(pk=interview.data["id"]).update(scheduled_at=timezone.now() - timedelta(minutes=5))
    done = hm.post(
        f"/api/v1/interviews/{interview.data['id']}/complete/",
        {"feedback": "Excellent", "rating": 5},
        format="json",
    )
    assert done.data["status"] == "completed"

    # 4. HR: offer → submit → approve → send → accept.
    offer = hr.post(
        OFFERS,
        {
            "application": app_id,
            "salary": "1500.00",
            "start_date": (timezone.localdate() + timedelta(days=30)).isoformat(),
        },
        format="json",
    )
    assert offer.status_code == 201, offer.content
    for action, expected in [
        ("submit", "pending_approval"),
        ("approve", "approved"),
        ("send", "sent"),
        ("accept", "accepted"),
    ]:
        res = hr.post(f"{OFFERS}{offer.data['id']}/{action}/")
        assert res.status_code == 200, (action, res.content)
        assert res.data["status"] == expected

    detail = hr.get(f"/api/v1/applications/{app_id}/").data
    assert detail["status"] == "hired"
    assert str(detail["average_score"]) == "4.33"
    assert detail["offer"]["status"] == "accepted"
    assert [i["status"] for i in detail["interviews"]] == ["completed"]

    job_after = hr.get(f"/api/v1/jobs/{job['id']}/").data
    assert job_after["status"] == "closed"  # BR-13: headcount 1 filled
    assert job_after["pipeline"]["hired"] == 1
    assert job_after["applications_count"] == 1
