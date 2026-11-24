"""F02 public careers + applications: BR-01, BR-04, BR-05, BR-06, BR-33 (ownership), BR-37 (tenant).
T-01, T-04, T-05, T-06, T-39, plus the Swagger workflow and OpenAPI schema."""

from datetime import timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.audit.models import AuditLog
from apps.recruitment.models import Application, ApplicationStatus, Candidate, JobStatus
from apps.recruitment.seed import dummy_pdf

from .factories import (
    ApplicationFactory,
    CandidateFactory,
    CompanyFactory,
    DepartmentFactory,
    JobFactory,
    default_company,
)

pytestmark = pytest.mark.django_db

APPLICATIONS = "/api/v1/applications/"


def public(slug, path=""):
    return f"/api/v1/public/companies/{slug}/{path}"


def pdf(name="cv.pdf", content=None):
    return SimpleUploadedFile(name, content or dummy_pdf("Test"), content_type="application/pdf")


def apply(client, slug, job, email="jane@example.com", cv=None, **extra):
    """`job` is a Job or a job id."""
    data = {"job": getattr(job, "pk", job), "full_name": "Jane Doe", "email": email, "cv": cv or pdf(), **extra}
    return client.post(public(slug, "applications/"), data, format="multipart")


def stored_cvs(settings):
    folder = settings.MEDIA_ROOT / "cvs"
    return sorted(folder.iterdir()) if folder.exists() else []


@pytest.fixture
def company(db):
    return default_company()


@pytest.fixture
def anon():
    return APIClient()


# --- public jobs (BR-01) -------------------------------------------------------------------------------


def test_public_jobs_show_only_open_jobs_not_past_closing_date(anon, company):
    today = timezone.localdate()
    visible = JobFactory(company=company, title="Open")
    JobFactory(company=company, title="Closes today", closes_on=today)
    hidden = [
        JobFactory(company=company, status=status)
        for status in (JobStatus.DRAFT, JobStatus.PENDING_APPROVAL, JobStatus.CLOSED, JobStatus.REJECTED)
    ]
    expired = JobFactory(company=company, closes_on=today - timedelta(days=1))

    res = anon.get(public(company.slug, "jobs/"))
    assert res.status_code == 200
    assert {r["title"] for r in res.data["results"]} == {"Open", "Closes today"}
    row = next(r for r in res.data["results"] if r["id"] == visible.pk)
    assert set(row) == {"id", "title", "description", "department", "headcount", "closes_on"}

    assert anon.get(public(company.slug, f"jobs/{visible.pk}/")).status_code == 200
    for job in [*hidden, expired]:
        res = anon.get(public(company.slug, f"jobs/{job.pk}/"))
        assert res.status_code == 404
        assert res.data["error"]["code"] == "not_found"


def test_unknown_or_inactive_company_slug_is_404(anon, company):
    job = JobFactory(company=company)
    inactive = CompanyFactory(slug="sleepy", name="Sleepy Co", is_active=False)
    JobFactory(company=inactive)
    for slug in ("nope", "sleepy"):
        assert anon.get(public(slug, "jobs/")).status_code == 404
        assert apply(anon, slug, job).status_code == 404
    assert not Application.objects.exists()


# --- T-06 public apply ------------------------------------------------------------------------------------


def test_T06_public_apply_creates_candidate_and_applied_application(anon, company, settings):
    job = JobFactory(company=company)
    res = apply(anon, company.slug, job, email="Jane@Example.com", phone="+254700000001",
                cover_letter="Hello")  # fmt: skip
    assert res.status_code == 201, res.content
    assert res.data["status"] == "applied" and res.data["job"] == job.pk

    application = Application.objects.get(pk=res.data["id"])
    assert (application.company, application.status, application.source) == (company, "applied", "careers")
    assert application.candidate.email == "jane@example.com"
    assert application.cv_file.name.startswith("cvs/") and application.cv_file.name.endswith(".pdf")
    assert "cv.pdf" not in application.cv_file.name  # random name, never the client's
    assert len(stored_cvs(settings)) == 1

    entry = AuditLog.objects.get(action="application.created")
    assert (entry.actor, entry.company_id) == (None, company.pk)
    assert "cv" not in entry.changes


def test_missing_cv_is_a_field_error(anon, company):
    job = JobFactory(company=company)
    res = anon.post(public(company.slug, "applications/"),
                    {"job": job.pk, "full_name": "A", "email": "a@example.com"}, format="multipart")  # fmt: skip
    assert res.status_code == 400
    assert "cv" in res.data["error"]["fields"]


# --- T-01 / BR-05: job not open -----------------------------------------------------------------------


@pytest.mark.parametrize(
    "status", [JobStatus.DRAFT, JobStatus.PENDING_APPROVAL, JobStatus.CLOSED, JobStatus.REJECTED]
)
def test_T01_apply_to_non_open_job_is_409(anon, company, settings, status):
    job = JobFactory(company=company, status=status)
    res = apply(anon, company.slug, job)
    assert res.status_code == 409
    assert res.data["error"]["code"] == "job_not_open"
    assert not Application.objects.exists() and not Candidate.objects.exists()
    assert stored_cvs(settings) == []


def test_T01_apply_after_closing_date_is_409_but_on_closing_day_is_ok(anon, company):
    today = timezone.localdate()
    expired = JobFactory(company=company, closes_on=today - timedelta(days=1))
    assert apply(anon, company.slug, expired).data["error"]["code"] == "job_not_open"
    last_day = JobFactory(company=company, closes_on=today)
    assert apply(anon, company.slug, last_day).status_code == 201


# --- T-04 / BR-04: duplicates, candidate reuse ------------------------------------------------------------


def test_T04_second_application_same_email_is_409(anon, company, settings):
    job = JobFactory(company=company)
    assert apply(anon, company.slug, job, email="sam@example.com").status_code == 201
    res = apply(anon, company.slug, job, email="  SAM@example.COM ")
    assert res.status_code == 409
    assert res.data["error"]["code"] == "duplicate_application"
    assert Application.objects.count() == 1
    assert len(stored_cvs(settings)) == 1  # the rejected upload was not kept


def test_existing_candidate_is_reused_for_another_job(anon, company):
    first, second = JobFactory(company=company), JobFactory(company=company)
    apply(anon, company.slug, first, email="sam@example.com")
    assert apply(anon, company.slug, second, email="Sam@Example.com").status_code == 201
    assert Candidate.objects.count() == 1
    candidate = Candidate.objects.get()
    assert candidate.applications.count() == 2
    # each application keeps its own CV file
    names = set(candidate.applications.values_list("cv_file", flat=True))
    assert len(names) == 2


# --- T-05 / BR-06: CV checks --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("filename", "content"),
    [
        ("cv.pdf", b"MZ\x90\x00\x03\x00\x00\x00 fake exe renamed to pdf"),
        ("cv.pdf", b"PK\x03\x04 a docx renamed to pdf"),
        ("cv.pdf", b""),
    ],
)
def test_T05_non_pdf_content_is_invalid_file(anon, company, settings, filename, content):
    job = JobFactory(company=company)
    cv = SimpleUploadedFile(filename, content, content_type="application/pdf")
    res = apply(anon, company.slug, job, cv=cv)
    assert res.status_code == 400
    assert res.data["error"]["code"] in ("invalid_file", "validation_error")  # empty file: DRF field
    assert "cv" in res.data["error"]["fields"]
    assert not Application.objects.exists()
    assert stored_cvs(settings) == []


def test_T05_exe_renamed_to_pdf_is_invalid_file(anon, company):
    job = JobFactory(company=company)
    cv = SimpleUploadedFile("cv.pdf", b"MZ\x90\x00 windows exe", content_type="application/pdf")
    res = apply(anon, company.slug, job, cv=cv)
    assert res.data["error"]["code"] == "invalid_file"


def test_T05_cv_over_5mb_is_invalid_file(anon, company, settings):
    job = JobFactory(company=company)
    big = b"%PDF-1.4\n" + b"0" * (5 * 1024 * 1024)
    res = apply(anon, company.slug, job, cv=pdf(content=big))
    assert res.status_code == 400
    assert res.data["error"]["code"] == "invalid_file"
    assert stored_cvs(settings) == []


def test_exactly_5mb_pdf_is_accepted(anon, company):
    job = JobFactory(company=company)
    content = b"%PDF-1.4\n" + b"0" * (5 * 1024 * 1024 - 9)
    assert apply(anon, company.slug, job, cv=pdf(content=content)).status_code == 201


# --- throttle --------------------------------------------------------------------------------------------


def test_public_apply_is_throttled_10_per_hour_per_ip(anon, company):
    job = JobFactory(company=company)
    for i in range(10):
        assert apply(anon, company.slug, job, email=f"p{i}@example.com").status_code == 201
    res = apply(anon, company.slug, job, email="p10@example.com")
    assert res.status_code == 429
    assert res.data["error"]["code"] == "throttled"


# --- BR-37 public isolation (T-39) -----------------------------------------------------------------------


def test_T39_public_endpoints_never_cross_companies(anon, company):
    horizon = CompanyFactory(slug="horizon", name="Horizon")
    omni_job = JobFactory(company=company, title="Omni job")
    JobFactory(company=horizon, title="Horizon job")

    titles = [r["title"] for r in anon.get(public("horizon", "jobs/")).data["results"]]
    assert titles == ["Horizon job"]
    assert anon.get(public("horizon", f"jobs/{omni_job.pk}/")).status_code == 404
    res = apply(anon, "horizon", omni_job)
    assert res.status_code == 400
    assert set(res.data["error"]["fields"]) == {"job"}
    assert not Application.objects.exists()


def test_same_email_is_a_separate_candidate_in_each_company(anon, company):
    horizon = CompanyFactory(slug="horizon", name="Horizon")
    apply(anon, company.slug, JobFactory(company=company), email="sam@example.com")
    assert apply(anon, "horizon", JobFactory(company=horizon), email="sam@example.com").status_code == 201
    assert Candidate.objects.filter(email="sam@example.com").count() == 2
    assert set(Candidate.objects.values_list("company__slug", flat=True)) == {company.slug, "horizon"}


# --- applications API: scope, search, transitions ----------------------------------------------------


@pytest.mark.parametrize("role", [Role.EMPLOYEE, Role.PAYROLL_OFFICER])
def test_other_roles_get_403_on_applications(auth_client, role):
    client, _ = auth_client(role)
    application = ApplicationFactory()
    assert client.get(APPLICATIONS).status_code == 403
    assert client.get(f"{APPLICATIONS}{application.pk}/").status_code == 403
    assert client.get(f"{APPLICATIONS}{application.pk}/cv/").status_code == 403
    res = client.post(f"{APPLICATIONS}{application.pk}/transition/", {"to": "screening"}, format="json")
    assert res.status_code == 403


def test_hr_lists_with_search_and_filters(auth_client):
    client, _ = auth_client(Role.HR_ADMIN)
    job = JobFactory()
    ada = ApplicationFactory(job=job, candidate=CandidateFactory(full_name="Ada Lovelace"))
    ApplicationFactory(job=job, status=ApplicationStatus.SCREENING)
    ApplicationFactory()

    assert client.get(APPLICATIONS).data["count"] == 3
    res = client.get(APPLICATIONS, {"search": "lovelace"})
    assert [r["id"] for r in res.data["results"]] == [ada.pk]
    assert res.data["results"][0]["candidate"]["full_name"] == "Ada Lovelace"
    assert res.data["results"][0]["job"]["title"] == job.title
    assert client.get(APPLICATIONS, {"search": ada.candidate.email}).data["count"] == 1
    assert client.get(APPLICATIONS, {"job": job.pk}).data["count"] == 2
    assert client.get(APPLICATIONS, {"status": "screening"}).data["count"] == 1


def test_transition_rules(auth_client):
    client, _ = auth_client(Role.HR_ADMIN)
    application = ApplicationFactory()
    url = f"{APPLICATIONS}{application.pk}/transition/"

    res = client.post(url, {"to": "interview"}, format="json")  # only via S1-a2 services
    assert res.status_code == 400 and "to" in res.data["error"]["fields"]

    res = client.post(url, {"to": "rejected"}, format="json")
    assert res.status_code == 400 and "reason" in res.data["error"]["fields"]

    assert client.post(url, {"to": "screening"}, format="json").data["status"] == "screening"
    res = client.post(url, {"to": "rejected", "reason": "Not a fit"}, format="json")
    assert (res.data["status"], res.data["rejected_reason"]) == ("rejected", "Not a fit")

    res = client.post(url, {"to": "withdrawn"}, format="json")  # final state
    assert res.status_code == 409
    assert res.data["error"]["code"] == "invalid_transition"
    entry = AuditLog.objects.filter(entity="Application", action="application.rejected").get()
    assert entry.changes["reason"] == "Not a fit"


def test_detail_status_history_lists_transitions_from_audit_log(auth_client):
    """D-25: screening / rejected / withdrawn changes appear on the detail, oldest first, no IP."""
    client, hr = auth_client(Role.HR_ADMIN)
    rejected = ApplicationFactory()
    url = f"{APPLICATIONS}{rejected.pk}/"
    assert client.get(url).data["status_history"] == []

    client.post(f"{url}transition/", {"to": "screening"}, format="json")
    client.post(f"{url}transition/", {"to": "rejected", "reason": "Not a fit"}, format="json")
    history = client.get(url).data["status_history"]
    assert [(h["from_status"], h["to_status"], h["reason"]) for h in history] == [
        ("applied", "screening", ""),
        ("screening", "rejected", "Not a fit"),
    ]
    assert history[0]["actor_name"] == hr.full_name
    assert set(history[0]) == {"at", "from_status", "to_status", "actor_name", "reason"}

    # The owner HM sees the history too (audit-logs/ itself stays HR-only).
    hm_client, manager = auth_client(Role.HIRING_MANAGER)
    withdrawn = ApplicationFactory(job=JobFactory(company=manager.company, hiring_manager=manager))
    hm_client.post(f"{APPLICATIONS}{withdrawn.pk}/transition/", {"to": "withdrawn"}, format="json")
    history = hm_client.get(f"{APPLICATIONS}{withdrawn.pk}/").data["status_history"]
    assert [(h["to_status"], h["actor_name"]) for h in history] == [("withdrawn", manager.full_name)]


# --- BR-33 ownership: manager vs manager2 ---------------------------------------------------------------


def test_hiring_manager_sees_only_applications_to_own_jobs(auth_client):
    client, manager = auth_client(Role.HIRING_MANAGER)
    mine = ApplicationFactory(job=JobFactory(company=manager.company, hiring_manager=manager))
    theirs = ApplicationFactory()  # same company, another hiring manager's job

    assert [r["id"] for r in client.get(APPLICATIONS).data["results"]] == [mine.pk]
    res = client.post(f"{APPLICATIONS}{mine.pk}/transition/", {"to": "withdrawn"}, format="json")
    assert res.data["status"] == "withdrawn"

    for res in (
        client.get(f"{APPLICATIONS}{theirs.pk}/"),
        client.get(f"{APPLICATIONS}{theirs.pk}/cv/"),
        client.post(f"{APPLICATIONS}{theirs.pk}/transition/", {"to": "screening"}, format="json"),
    ):
        assert res.status_code == 404
        assert res.data["error"]["code"] == "not_found"
    theirs.refresh_from_db()
    assert theirs.status == ApplicationStatus.APPLIED


# --- BR-37 tenant isolation for applications (T-39) ----------------------------------------------------


def test_T39_other_company_applications_are_404(auth_client):
    foreign = ApplicationFactory(job=JobFactory(company=CompanyFactory(slug="horizon", name="Horizon")))
    client, _ = auth_client(Role.HR_ADMIN)
    assert client.get(APPLICATIONS).data["count"] == 0
    assert client.get(APPLICATIONS, {"job": foreign.job_id}).data["count"] == 0
    assert client.get(f"{APPLICATIONS}{foreign.pk}/").status_code == 404
    assert client.get(f"{APPLICATIONS}{foreign.pk}/cv/").status_code == 404
    res = client.post(f"{APPLICATIONS}{foreign.pk}/transition/", {"to": "screening"}, format="json")
    assert res.status_code == 404


# --- CV download (BR-06) ------------------------------------------------------------------------------


def test_cv_download_for_authorised_users_is_audited(auth_client, anon, company):
    job = JobFactory(company=company)
    application_id = apply(anon, company.slug, job).data["id"]
    client, hr_user = auth_client(Role.HR_ADMIN)

    res = client.get(f"{APPLICATIONS}{application_id}/cv/")
    assert res.status_code == 200
    assert res["Content-Type"] == "application/pdf"
    assert f'filename="cv-application-{application_id}.pdf"' in res["Content-Disposition"]
    assert b"".join(res.streaming_content).startswith(b"%PDF-")
    entry = AuditLog.objects.get(action="application.cv_downloaded")
    assert (entry.actor, entry.entity_id) == (hr_user, str(application_id))

    owner_client, _ = auth_client(Role.HIRING_MANAGER)
    assert owner_client.get(f"{APPLICATIONS}{application_id}/cv/").status_code == 404  # not their job
    assert APIClient().get(f"{APPLICATIONS}{application_id}/cv/").status_code == 401


def test_cv_download_uses_x_accel_redirect_in_production_mode(auth_client, anon, company):
    application_id = apply(anon, company.slug, JobFactory(company=company)).data["id"]
    client, _ = auth_client(Role.HR_ADMIN)
    with override_settings(USE_X_ACCEL=True):
        res = client.get(f"{APPLICATIONS}{application_id}/cv/")
    name = Application.objects.get(pk=application_id).cv_file.name
    assert res.status_code == 200
    assert res["X-Accel-Redirect"] == f"/protected-media/{name}"
    assert res.content == b""


def test_cv_download_without_file_is_404(auth_client):
    client, _ = auth_client(Role.HR_ADMIN)
    application = ApplicationFactory()  # no cv_file
    assert client.get(f"{APPLICATIONS}{application.pk}/cv/").status_code == 404


def test_media_files_are_not_served_publicly(anon, company):
    application_id = apply(anon, company.slug, JobFactory(company=company)).data["id"]
    name = Application.objects.get(pk=application_id).cv_file.name
    assert anon.get(f"/media/{name}").status_code == 404


# --- the Swagger workflow, end to end --------------------------------------------------------------------


def test_workflow_hm_creates_hr_approves_public_apply_screening_counts(auth_client, anon, company):
    hm_client, _ = auth_client(Role.HIRING_MANAGER)
    hr_client, _ = auth_client(Role.HR_ADMIN)
    department = DepartmentFactory(company=company)

    job = hm_client.post(
        "/api/v1/jobs/",
        {
            "title": "QA Engineer",
            "description": "Tests things.",
            "department": department.pk,
            "headcount": 1,
            "salary_min": "1000.00",
            "salary_max": "1500.00",
            "closes_on": str(timezone.localdate() + timedelta(days=10)),
        },
        format="json",
    ).data
    assert anon.get(public(company.slug, "jobs/")).data["count"] == 0  # draft: not on Careers
    hm_client.post(f"/api/v1/jobs/{job['id']}/submit/")
    hr_client.post(f"/api/v1/jobs/{job['id']}/approve/")
    assert anon.get(public(company.slug, "jobs/")).data["count"] == 1

    application = apply(anon, company.slug, job["id"]).data
    pipeline = hr_client.get(f"/api/v1/jobs/{job['id']}/").data["pipeline"]
    assert pipeline["applied"] == 1 and pipeline["screening"] == 0

    hr_client.post(f"{APPLICATIONS}{application['id']}/transition/", {"to": "screening"}, format="json")
    detail = hr_client.get(f"/api/v1/jobs/{job['id']}/").data
    assert (detail["pipeline"]["applied"], detail["pipeline"]["screening"]) == (0, 1)
    assert detail["applications_count"] == 1


# --- OpenAPI --------------------------------------------------------------------------------------------


def test_openapi_schema_generates_without_warnings(tmp_path):
    out = tmp_path / "schema.yaml"
    call_command("spectacular", "--validate", "--fail-on-warn", "--file", str(out))
    text = out.read_text(encoding="utf-8")
    for route in (
        "/api/v1/jobs/{id}/approve/",
        "/api/v1/applications/{id}/cv/",
        "/api/v1/public/companies/{slug}/jobs/",
        "/api/v1/public/companies/{slug}/applications/",
        "/api/v1/departments/",
    ):
        assert route in text
