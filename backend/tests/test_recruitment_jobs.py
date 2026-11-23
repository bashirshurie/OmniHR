"""F01 jobs + departments: BR-02, BR-03, BR-13, BR-33 (ownership), BR-37 (tenant), job_not_editable,
department_in_use. T-02, T-03, T-35 (part), T-39, T-40."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.accounts.models import Role
from apps.audit.models import AuditLog
from apps.recruitment.models import ApplicationStatus, Job, JobStatus
from apps.recruitment.services import close_job_if_filled

from .factories import (
    ApplicationFactory,
    CompanyFactory,
    DepartmentFactory,
    JobFactory,
    UserFactory,
    default_company,
)

pytestmark = pytest.mark.django_db

JOBS = "/api/v1/jobs/"
DEPARTMENTS = "/api/v1/departments/"


def today():
    return timezone.localdate()


def job_url(job, action=None):
    return f"{JOBS}{job.pk}/" + (f"{action}/" if action else "")


def job_payload(department, **overrides):
    data = {
        "title": "Backend Engineer",
        "description": "Builds APIs.",
        "department": department.pk,
        "headcount": 2,
        "salary_min": "1500.00",
        "salary_max": "2500.00",
        "closes_on": str(today() + timedelta(days=14)),
    }
    data.update(overrides)
    return data


@pytest.fixture
def hm(auth_client):
    return auth_client(Role.HIRING_MANAGER)


@pytest.fixture
def hr(auth_client):
    return auth_client(Role.HR_ADMIN)


@pytest.fixture
def department(db):
    return DepartmentFactory(company=default_company())


# --- lifecycle (F01) ---------------------------------------------------------------------------------


def test_full_job_lifecycle_hm_create_submit_hr_approve_close(hm, hr, department):
    hm_client, manager = hm
    hr_client, hr_user = hr

    res = hm_client.post(JOBS, job_payload(department, hiring_manager=hr_user.pk, status="open"), format="json")
    assert res.status_code == 201, res.content
    job = Job.objects.get(pk=res.data["id"])
    # hiring_manager and status never come from the body
    assert (job.hiring_manager, job.status, job.company_id) == (manager, JobStatus.DRAFT, manager.company_id)
    assert res.data["applications_count"] == 0
    assert res.data["pipeline"] == dict.fromkeys(ApplicationStatus.values, 0)

    assert hm_client.post(job_url(job, "submit")).data["status"] == JobStatus.PENDING_APPROVAL
    res = hr_client.post(job_url(job, "approve"))
    assert res.status_code == 200
    assert (res.data["status"], res.data["approved_by"]) == (JobStatus.OPEN, hr_user.pk)
    assert res.data["approved_at"]
    assert hr_client.post(job_url(job, "close")).data["status"] == JobStatus.CLOSED

    actions = list(
        AuditLog.objects.filter(entity="Job", entity_id=str(job.pk)).values_list("action", flat=True)
    )
    assert set(actions) == {"job.created", "job.submitted", "job.approved", "job.closed"}


def test_reject_requires_reason_then_revise_back_to_draft(hm, hr, department):
    hm_client, manager = hm
    hr_client, _ = hr
    job = JobFactory(company=manager.company, hiring_manager=manager, status=JobStatus.PENDING_APPROVAL)

    res = hr_client.post(job_url(job, "reject"), {}, format="json")
    assert res.status_code == 400
    assert "reason" in res.data["error"]["fields"]

    res = hr_client.post(job_url(job, "reject"), {"reason": "Budget not approved"}, format="json")
    assert (res.data["status"], res.data["reject_reason"]) == (JobStatus.REJECTED, "Budget not approved")

    res = hm_client.post(job_url(job, "revise"))
    assert res.data["status"] == JobStatus.DRAFT
    assert res.data["reject_reason"] == "Budget not approved"  # kept so the HM knows what to fix


@pytest.mark.parametrize(
    ("status", "action", "who"),
    [
        (JobStatus.DRAFT, "approve", "hr"),
        (JobStatus.OPEN, "submit", "hm"),
        (JobStatus.CLOSED, "close", "hr"),
        (JobStatus.DRAFT, "revise", "hm"),
        (JobStatus.OPEN, "reject", "hr"),
    ],
)
def test_invalid_job_transitions_are_409(hm, hr, status, action, who):
    hm_client, manager = hm
    client = hm_client if who == "hm" else hr[0]
    job = JobFactory(company=manager.company, hiring_manager=manager, status=status)
    res = client.post(job_url(job, action), {"reason": "x"}, format="json")
    assert res.status_code == 409
    assert res.data["error"]["code"] == "invalid_transition"
    job.refresh_from_db()
    assert job.status == status


# --- BR-02 / T-02: role checks -------------------------------------------------------------------------


@pytest.mark.parametrize("action", ["approve", "reject", "close"])
def test_T02_hiring_manager_cannot_approve_reject_or_close(hm, action):
    client, manager = hm
    job = JobFactory(company=manager.company, hiring_manager=manager, status=JobStatus.PENDING_APPROVAL)
    res = client.post(job_url(job, action), {"reason": "x"}, format="json")
    assert res.status_code == 403
    assert res.data["error"]["code"] == "forbidden"
    job.refresh_from_db()
    assert job.status == JobStatus.PENDING_APPROVAL


@pytest.mark.parametrize("action", ["submit", "revise"])
def test_hr_cannot_do_hiring_manager_actions(hr, action):
    client, _ = hr
    job = JobFactory(status=JobStatus.DRAFT)
    assert client.post(job_url(job, action)).status_code == 403


def test_hr_cannot_create_jobs(hr, department):
    client, _ = hr
    assert client.post(JOBS, job_payload(department), format="json").status_code == 403


@pytest.mark.parametrize("role", [Role.EMPLOYEE, Role.PAYROLL_OFFICER])
def test_other_roles_get_403_on_jobs(auth_client, role):
    client, _ = auth_client(role)
    job = JobFactory()
    assert client.get(JOBS).status_code == 403
    assert client.get(job_url(job)).status_code == 403
    assert client.post(job_url(job, "approve")).status_code == 403


# --- BR-03 / T-03: field errors -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"salary_min": "3000.00", "salary_max": "2000.00"}, "salary_max"),
        ({"headcount": 0}, "headcount"),
        ({"closes_on": "2020-01-01"}, "closes_on"),
    ],
)
def test_T03_invalid_job_fields_are_400_field_errors(hm, department, overrides, field):
    client, _ = hm
    res = client.post(JOBS, job_payload(department, **overrides), format="json")
    assert res.status_code == 400
    assert res.data["error"]["code"] == "validation_error"
    assert field in res.data["error"]["fields"]
    assert not Job.objects.exists()


def test_closes_on_today_is_allowed(hm, department):
    client, _ = hm
    res = client.post(JOBS, job_payload(department, closes_on=str(today())), format="json")
    assert res.status_code == 201


def test_patch_salary_checked_against_stored_values(hm):
    client, manager = hm
    job = JobFactory(company=manager.company, hiring_manager=manager, status=JobStatus.DRAFT)
    res = client.patch(job_url(job), {"salary_min": "5000.00"}, format="json")  # max is 2000
    assert res.status_code == 400
    assert "salary_max" in res.data["error"]["fields"]


def test_cannot_submit_or_approve_after_closing_date_passed(hm, hr):
    hm_client, manager = hm
    past = today() - timedelta(days=1)
    draft = JobFactory(company=manager.company, hiring_manager=manager, status=JobStatus.DRAFT, closes_on=past)
    res = hm_client.post(job_url(draft, "submit"))
    assert res.status_code == 400 and "closes_on" in res.data["error"]["fields"]

    pending = JobFactory(
        company=manager.company, hiring_manager=manager, status=JobStatus.PENDING_APPROVAL, closes_on=past
    )
    res = hr[0].post(job_url(pending, "approve"))
    assert res.status_code == 400 and "closes_on" in res.data["error"]["fields"]
    pending.refresh_from_db()
    assert pending.status == JobStatus.PENDING_APPROVAL


# --- editing rules (job_not_editable) ----------------------------------------------------------------


def test_owner_edits_and_deletes_only_while_draft(hm):
    client, manager = hm
    draft = JobFactory(company=manager.company, hiring_manager=manager, status=JobStatus.DRAFT)
    res = client.patch(job_url(draft), {"title": "Renamed", "status": "open"}, format="json")
    assert res.status_code == 200
    draft.refresh_from_db()
    assert (draft.title, draft.status) == ("Renamed", JobStatus.DRAFT)  # status ignored

    for status in (JobStatus.PENDING_APPROVAL, JobStatus.OPEN, JobStatus.CLOSED, JobStatus.REJECTED):
        job = JobFactory(company=manager.company, hiring_manager=manager, status=status)
        res = client.patch(job_url(job), {"title": "x"}, format="json")
        assert res.status_code == 409
        assert res.data["error"]["code"] == "job_not_editable"
        assert client.delete(job_url(job)).status_code == 409

    assert client.delete(job_url(draft)).status_code == 204
    assert not Job.objects.filter(pk=draft.pk).exists()


# --- list: pipeline, search, filters ------------------------------------------------------------------


def test_list_includes_pipeline_counts_search_and_filters(hr):
    client, hr_user = hr
    backend = JobFactory(title="Backend Engineer")
    JobFactory(title="Accountant", status=JobStatus.DRAFT)
    ApplicationFactory.create_batch(2, job=backend)
    ApplicationFactory(job=backend, status=ApplicationStatus.SCREENING)

    res = client.get(JOBS, {"search": "backend"})
    assert res.data["count"] == 1
    row = res.data["results"][0]
    assert row["applications_count"] == 3
    assert row["pipeline"]["applied"] == 2 and row["pipeline"]["screening"] == 1

    assert client.get(JOBS, {"status": "draft"}).data["count"] == 1
    assert client.get(JOBS, {"department": backend.department_id}).data["count"] == 1
    assert client.get(JOBS, {"hiring_manager": backend.hiring_manager_id}).data["count"] == 1
    assert client.get(JOBS, {"page_size": 1}).data["next"]


# --- BR-33 ownership (manager vs manager2) ------------------------------------------------------------


def test_hiring_manager_sees_only_own_jobs_others_are_404(auth_client):
    client, manager2 = auth_client(Role.HIRING_MANAGER)
    mine = JobFactory(company=manager2.company, hiring_manager=manager2, status=JobStatus.DRAFT)
    theirs = JobFactory(company=manager2.company, status=JobStatus.DRAFT)  # another HM, same company

    assert [r["id"] for r in client.get(JOBS).data["results"]] == [mine.pk]
    for res in (
        client.get(job_url(theirs)),
        client.patch(job_url(theirs), {"title": "x"}, format="json"),
        client.delete(job_url(theirs)),
        client.post(job_url(theirs, "submit")),
    ):
        assert res.status_code == 404
        assert res.data["error"]["code"] == "not_found"
    theirs.refresh_from_db()
    assert theirs.status == JobStatus.DRAFT


# --- BR-37 tenant isolation (T-39) + cross-tenant FK (T-40) --------------------------------------------


def test_T39_other_company_jobs_are_invisible_and_404(auth_client):
    other = CompanyFactory(slug="horizon", name="Horizon")
    foreign = JobFactory(company=other, status=JobStatus.PENDING_APPROVAL)
    client, _ = auth_client(Role.HR_ADMIN)
    JobFactory()

    assert foreign.pk not in [r["id"] for r in client.get(JOBS).data["results"]]
    assert client.get(JOBS, {"hiring_manager": foreign.hiring_manager_id}).data["count"] == 0
    assert client.get(job_url(foreign)).status_code == 404
    assert client.post(job_url(foreign, "approve")).status_code == 404
    foreign.refresh_from_db()
    assert foreign.status == JobStatus.PENDING_APPROVAL


def test_T40_department_of_another_company_is_rejected(hm):
    client, _ = hm
    foreign_department = DepartmentFactory(company=CompanyFactory(slug="horizon", name="Horizon"))
    res = client.post(JOBS, job_payload(foreign_department), format="json")
    assert res.status_code == 400
    assert set(res.data["error"]["fields"]) == {"department"}


# --- BR-13 helper --------------------------------------------------------------------------------------


def test_close_job_if_filled_closes_when_hired_reaches_headcount(db):
    job = JobFactory(headcount=2)
    ApplicationFactory(job=job, status=ApplicationStatus.HIRED)
    assert close_job_if_filled(job) is False
    job.refresh_from_db()
    assert job.status == JobStatus.OPEN

    ApplicationFactory(job=job, status=ApplicationStatus.HIRED)
    assert close_job_if_filled(job) is True
    job.refresh_from_db()
    assert job.status == JobStatus.CLOSED
    entry = AuditLog.objects.get(entity="Job", action="job.closed")
    assert entry.changes["reason"] == "filled"
    assert entry.company_id == job.company_id

    assert close_job_if_filled(job) is False  # already closed: no-op


def test_close_job_if_filled_ignores_non_open_jobs(db):
    job = JobFactory(status=JobStatus.DRAFT, headcount=1)
    ApplicationFactory(job=job, status=ApplicationStatus.HIRED)
    assert close_job_if_filled(job) is False
    job.refresh_from_db()
    assert job.status == JobStatus.DRAFT


# --- departments ---------------------------------------------------------------------------------------


@pytest.mark.parametrize("role", Role.values)
def test_every_role_reads_departments(auth_client, role):
    client, user = auth_client(role)
    DepartmentFactory(company=user.company, name="Engineering")
    DepartmentFactory(company=CompanyFactory(slug="horizon", name="Horizon"), name="Fleet")
    res = client.get(DEPARTMENTS)
    assert res.status_code == 200
    assert [r["name"] for r in res.data["results"]] == ["Engineering"]


@pytest.mark.parametrize("role", [Role.HIRING_MANAGER, Role.EMPLOYEE, Role.PAYROLL_OFFICER])
def test_only_hr_writes_departments(auth_client, role):
    client, user = auth_client(role)
    dept = DepartmentFactory(company=user.company)
    assert client.post(DEPARTMENTS, {"name": "X"}, format="json").status_code == 403
    assert client.patch(f"{DEPARTMENTS}{dept.pk}/", {"name": "Y"}, format="json").status_code == 403
    assert client.delete(f"{DEPARTMENTS}{dept.pk}/").status_code == 403


def test_hr_department_crud_unique_per_company_and_in_use(hr):
    client, hr_user = hr
    head = UserFactory(company=hr_user.company)
    res = client.post(DEPARTMENTS, {"name": "Engineering", "head": head.pk}, format="json")
    assert res.status_code == 201
    assert res.data["head_name"] == head.full_name

    dup = client.post(DEPARTMENTS, {"name": "Engineering"}, format="json")
    assert dup.status_code == 400
    # same name in another company is fine
    DepartmentFactory(company=CompanyFactory(slug="horizon", name="Horizon"), name="Engineering")

    dept_id = res.data["id"]
    JobFactory(company=hr_user.company, department_id=dept_id)
    res = client.delete(f"{DEPARTMENTS}{dept_id}/")
    assert res.status_code == 409
    assert res.data["error"]["code"] == "department_in_use"

    empty = client.post(DEPARTMENTS, {"name": "Temp"}, format="json").data["id"]
    assert client.delete(f"{DEPARTMENTS}{empty}/").status_code == 204


def test_T40_department_head_from_another_company_rejected(hr):
    client, _ = hr
    foreign_user = UserFactory(company=CompanyFactory(slug="horizon", name="Horizon"))
    res = client.post(DEPARTMENTS, {"name": "Ops", "head": foreign_user.pk}, format="json")
    assert res.status_code == 400
    assert set(res.data["error"]["fields"]) == {"head"}
