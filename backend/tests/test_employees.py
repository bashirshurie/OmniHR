"""S2-a — employees & onboarding (F06, F07): BR-14, BR-15, BR-16, BR-33, BR-36, BR-37,
D-27…D-32; T-11, T-13…T-16, T-39, T-40."""

import io
import json
import logging
import threading
from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.management import call_command
from django.db import connection
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.audit.models import AuditLog
from apps.employees import services
from apps.employees.models import Employee, EmployeeStatus, ImmutableFieldError, OnboardingTask, OwnerRole
from apps.recruitment.models import Application, ApplicationStatus, JobStatus, Offer, OfferStatus
from apps.recruitment.services import business_today

from .conftest import login
from .factories import CompanyFactory, DepartmentFactory, UserFactory, default_company
from .test_recruitment_offers import offer_url, sent_offer

pytestmark = pytest.mark.django_db

EMPLOYEES = "/api/v1/employees/"
TASKS = "/api/v1/onboarding-tasks/"
ME = "/api/v1/me/"
ME_EMPLOYEE = "/api/v1/me/employee/"


def emp_url(employee, action=""):
    return f"{EMPLOYEES}{employee.pk}/{action + '/' if action else ''}"


def task_url(task, action=""):
    return f"{TASKS}{task.pk}/{action + '/' if action else ''}"


def client_for(user) -> APIClient:
    client = APIClient()
    res = login(client, user)
    assert res.status_code == 200, res.content
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['access']}")
    return client


def hire(role=Role.EMPLOYEE, *, company=None, manager=None, department=None, salary="1000.00", actor=None):
    """A user (known password) linked to a new Employee through the real service (D-30)."""
    company = company or default_company()
    user = UserFactory(company=company, role=role)
    department = department or DepartmentFactory(company=company)
    employee, temp = services.create_employee(
        company,
        full_name=user.full_name,
        email=user.email,
        role=role,
        department=department,
        job_title="Fictional role",
        manager=manager,
        hire_date=business_today(),
        base_salary=Decimal(salary),
        actor=actor,
    )
    assert temp is None  # linked an existing user
    return employee


@pytest.fixture
def org():
    """HR, two managers with one report each, and a payroll officer (all with Employee records)."""
    hr = hire(Role.HR_ADMIN, salary="2500.00")
    m1 = hire(Role.HIRING_MANAGER, manager=hr, salary="2400.00")
    m2 = hire(Role.HIRING_MANAGER, manager=hr, salary="2000.00")
    e1 = hire(Role.EMPLOYEE, manager=m1, salary="1200.00")
    e2 = hire(Role.EMPLOYEE, manager=m2, salary="900.00")
    payroll = hire(Role.PAYROLL_OFFICER, manager=hr, salary="1500.00")
    return {"hr": hr, "m1": m1, "m2": m2, "e1": e1, "e2": e2, "payroll": payroll}


def as_(employee) -> APIClient:
    return client_for(employee.user)


# --- workflow step 5: accept → employee (BR-11, BR-14, T-11, T-13) -----------------------------------


def test_T11_accept_twice_creates_one_user_and_one_employee(org):
    hr = as_(org["hr"])
    offer = sent_offer()
    job = offer.application.job
    hm_employee = hire(Role.HIRING_MANAGER)
    job.hiring_manager = hm_employee.user
    job.save()
    users_before = User.objects.count()

    first = hr.post(offer_url(offer, "accept"))
    assert first.status_code == 200, first.content
    second = hr.post(offer_url(offer, "accept"))
    assert second.status_code == 200

    assert User.objects.count() == users_before + 1
    assert Employee.objects.filter(offer=offer).count() == 1
    employee = Employee.objects.select_related("user").get(offer=offer)
    assert first.data["employee"] == {"id": employee.pk, "employee_no": employee.employee_no}
    assert second.data["employee"] == first.data["employee"]
    assert first.data["temp_password"] and len(first.data["temp_password"]) >= 12
    assert second.data["temp_password"] is None

    candidate = offer.application.candidate
    user = employee.user
    assert (user.email, user.full_name, user.role) == (candidate.email, candidate.full_name, Role.EMPLOYEE)
    assert user.must_change_password is True
    assert user.check_password(first.data["temp_password"])
    assert employee.status == EmployeeStatus.ONBOARDING
    assert (employee.department_id, employee.job_title) == (job.department_id, job.title)
    assert (employee.hire_date, employee.base_salary) == (offer.start_date, offer.salary)  # D-24
    assert employee.manager == hm_employee
    assert employee.employee_no.startswith("ACM-")
    assert employee.onboarding_tasks.count() == 6


def test_accept_without_hm_employee_record_leaves_manager_empty(org):
    offer = sent_offer()  # its hiring manager is a plain user without an Employee
    as_(org["hr"]).post(offer_url(offer, "accept"))
    assert Employee.objects.get(offer=offer).manager is None


def test_new_employee_logs_in_with_temp_password_and_must_change_it(org):
    offer = sent_offer()
    res = as_(org["hr"]).post(offer_url(offer, "accept"))
    user = Employee.objects.get(offer=offer).user
    client = APIClient()
    tokens = login(client, user, password=res.data["temp_password"])
    assert tokens.status_code == 200
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens.data['access']}")
    assert tokens.data["user"]["must_change_password"] is True
    blocked = client.get(ME_EMPLOYEE)
    assert blocked.status_code == 403
    assert blocked.data["error"]["code"] == "password_change_required"


@pytest.mark.parametrize("where", ["same_company_with_employee", "other_company"])
def test_T13_email_in_use_rolls_back_everything(org, where):
    offer = sent_offer()
    candidate = offer.application.candidate
    if where == "same_company_with_employee":
        org["e1"].user.email = candidate.email
        org["e1"].user.save()
    else:
        UserFactory(company=CompanyFactory(slug="horizon"), email=candidate.email)
    hr = as_(org["hr"])  # log in first: the login itself is audited
    counts = (User.objects.count(), Employee.objects.count(), OnboardingTask.objects.count(), AuditLog.objects.count())

    res = hr.post(offer_url(offer, "accept"))

    assert res.status_code == 409
    assert res.data["error"]["code"] == "email_in_use"
    offer.refresh_from_db()
    application = Application.objects.select_related("job").get(pk=offer.application_id)
    assert (offer.status, offer.responded_at) == (OfferStatus.SENT, None)
    assert application.status == ApplicationStatus.OFFERED
    assert application.job.status == JobStatus.OPEN
    # Nothing was created or audited (rollback).
    assert (User.objects.count(), Employee.objects.count(), OnboardingTask.objects.count(), AuditLog.objects.count()) == counts


def test_D30_same_company_user_without_employee_is_linked(org):
    existing = UserFactory(role=Role.PAYROLL_OFFICER)
    offer = sent_offer()
    offer.application.candidate.email = existing.email.upper()  # case-insensitive (A-06)
    offer.application.candidate.save()

    res = as_(org["hr"]).post(offer_url(offer, "accept"))

    assert res.status_code == 200, res.content
    assert res.data["temp_password"] is None
    employee = Employee.objects.get(offer=offer)
    existing.refresh_from_db()
    assert employee.user == existing
    assert existing.role == Role.PAYROLL_OFFICER and existing.must_change_password is False


# --- BR-36: the temporary password is never stored in plain text, logged or audited --------------------


def test_BR36_temp_password_not_in_audit_log_or_logs(org, caplog):
    caplog.set_level(logging.DEBUG)
    offer = sent_offer()
    res = as_(org["hr"]).post(offer_url(offer, "accept"))
    temp = res.data["temp_password"]
    hr_create = as_(org["hr"]).post(
        EMPLOYEES,
        {
            "full_name": "Fictional Person",
            "email": "fictional.person@example.com",
            "department": org["e1"].department_id,
            "job_title": "Clerk",
            "hire_date": str(business_today()),
            "base_salary": "700.00",
        },
        format="json",
    )
    assert hr_create.status_code == 201, hr_create.content
    temp2 = hr_create.data["temp_password"]

    for secret in (temp, temp2):
        assert secret
        assert secret not in json.dumps([a.changes for a in AuditLog.objects.all()])
        assert secret not in caplog.text
        assert not User.objects.filter(password__contains=secret).exists()
    assert "welcome email sent to fictional.person@example.com" in caplog.text
    assert AuditLog.objects.filter(action="employee.created").count() == 6 + 2  # org fixture + 2


# --- BR-16: employee_no -----------------------------------------------------------------------------


def test_BR16_employee_no_sequence_is_per_company(org):
    numbers = sorted(Employee.objects.values_list("employee_no", flat=True))
    assert numbers == [f"ACM-{n:04d}" for n in range(1, 7)]
    horizon = CompanyFactory(slug="horizon", name="Horizon Logistics")
    first = hire(company=horizon)
    assert first.employee_no == "HOR-0001"  # same number space restarts in another company


def test_BR16_employee_no_cannot_change(org):
    employee = org["e1"]
    employee.employee_no = "ACM-9999"
    with pytest.raises(ImmutableFieldError):
        employee.save()

    res = as_(org["hr"]).patch(emp_url(org["e1"]), {"employee_no": "ACM-0500"}, format="json")
    assert res.status_code == 400
    assert "employee_no" in res.data["error"]["fields"]
    org["e1"].refresh_from_db()
    assert org["e1"].employee_no != "ACM-0500"


@pytest.mark.django_db(transaction=True)
def test_BR16_concurrent_hires_get_distinct_numbers():
    company = default_company()
    department = DepartmentFactory(company=company)
    users = [UserFactory(company=company) for _ in range(4)]
    barrier = threading.Barrier(len(users))
    results, errors = [], []

    def worker(user):
        try:
            barrier.wait()
            employee, _ = services.create_employee(
                company,
                full_name=user.full_name,
                email=user.email,
                role=Role.EMPLOYEE,
                department=department,
                job_title="Fictional",
                manager=None,
                hire_date=business_today(),
                base_salary=Decimal("500.00"),
                actor=None,
            )
            results.append(employee.employee_no)
        except Exception as exc:  # pragma: no cover - reported below
            errors.append(exc)
        finally:
            connection.close()

    threads = [threading.Thread(target=worker, args=(u,)) for u in users]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    assert sorted(results) == ["ACM-0001", "ACM-0002", "ACM-0003", "ACM-0004"]


# --- BR-15 / T-14: onboarding ------------------------------------------------------------------------


def test_new_employee_gets_the_six_task_template(org):
    employee = org["e1"]
    tasks = list(employee.onboarding_tasks.order_by("id"))
    assert [t.owner_role for t in tasks] == [OwnerRole.HR_ADMIN] * 3 + [OwnerRole.HIRING_MANAGER] + [OwnerRole.EMPLOYEE] * 2
    assert all(t.required and t.due_date >= employee.hire_date for t in tasks)


def test_T14_completing_last_required_task_activates_employee(org):
    hr = as_(org["hr"])
    employee = org["e1"]
    tasks = list(employee.onboarding_tasks.order_by("id"))
    for task in tasks[:-1]:
        assert hr.post(task_url(task, "complete")).status_code == 200
    employee.refresh_from_db()
    assert employee.status == EmployeeStatus.ONBOARDING

    res = hr.post(task_url(tasks[-1], "complete"))
    assert res.status_code == 200
    assert res.data["employee_status"] == EmployeeStatus.ACTIVE
    employee.refresh_from_db()
    assert employee.status == EmployeeStatus.ACTIVE
    assert AuditLog.objects.filter(action="employee.active", entity_id=str(employee.pk)).count() == 1


def test_BR15_optional_tasks_do_not_block_activation(org):
    employee = org["e1"]
    tasks = list(employee.onboarding_tasks.order_by("id"))
    OnboardingTask.objects.filter(pk=tasks[-1].pk).update(required=False)
    hr = as_(org["hr"])
    for task in tasks[:-1]:
        hr.post(task_url(task, "complete"))
    employee.refresh_from_db()
    assert employee.status == EmployeeStatus.ACTIVE


def test_completed_task_cannot_be_completed_again(org):
    task = org["e1"].onboarding_tasks.first()
    hr = as_(org["hr"])
    assert hr.post(task_url(task, "complete")).status_code == 200
    res = hr.post(task_url(task, "complete"))
    assert res.status_code == 409
    assert res.data["error"]["code"] == "invalid_transition"


# actor key → expected status per owner_role (EMPLOYEE, HIRING_MANAGER, HR_ADMIN) for e1's tasks.
COMPLETE_MATRIX = {
    "e1": (200, 403, 403),  # the employee themself
    "m1": (403, 200, 403),  # their manager
    "hr": (200, 200, 200),
    "m2": (404, 404, 404),  # another manager: outside the team → not found (BR-33)
    "e2": (404, 404, 404),  # another employee
    "payroll": (404, 404, 404),  # own tasks only (D-32): another employee's task is not found
}


@pytest.mark.parametrize("actor", list(COMPLETE_MATRIX))
@pytest.mark.parametrize("index,owner_role", [(0, OwnerRole.EMPLOYEE), (1, OwnerRole.HIRING_MANAGER), (2, OwnerRole.HR_ADMIN)])
def test_task_completion_permissions_by_owner_role(org, actor, index, owner_role):
    task = org["e1"].onboarding_tasks.filter(owner_role=owner_role).first()
    res = as_(org[actor]).post(task_url(task, "complete"))
    assert res.status_code == COMPLETE_MATRIX[actor][index], res.content
    task.refresh_from_db()
    assert task.is_done is (res.status_code == 200)


def test_onboarding_task_list_scope_and_filters(org):
    hr = as_(org["hr"])
    e1_task = org["e1"].onboarding_tasks.first()
    hr.post(task_url(e1_task, "complete"))

    own = as_(org["e1"]).get(TASKS).data
    assert {t["employee"] for t in own["results"]} == {org["e1"].pk}
    team = as_(org["m1"]).get(TASKS, {"page_size": 100}).data
    assert {t["employee"] for t in team["results"]} == {org["e1"].pk, org["m1"].pk}
    done = hr.get(TASKS, {"employee": org["e1"].pk, "status": "done"}).data
    assert [t["id"] for t in done["results"]] == [e1_task.pk]
    open_ = hr.get(TASKS, {"employee": org["e1"].pk, "status": "open", "owner_role": "EMPLOYEE"}).data
    assert open_["count"] == 2 and all(t["can_complete"] for t in open_["results"])
    payroll_own = as_(org["payroll"]).get(TASKS).data  # D-32: own tasks only
    assert {t["employee"] for t in payroll_own["results"]} == {org["payroll"].pk}


def test_D32_payroll_completes_own_employee_task_but_not_others(org):
    client = as_(org["payroll"])
    own = org["payroll"].onboarding_tasks.get(title="Read the employee handbook")
    res = client.post(task_url(own, "complete"))
    assert res.status_code == 200, res.content
    assert res.data["is_done"] is True
    # Own HR-owned task: in scope, but not theirs to complete.
    own_hr_task = org["payroll"].onboarding_tasks.filter(owner_role=OwnerRole.HR_ADMIN).first()
    assert client.post(task_url(own_hr_task, "complete")).status_code == 403
    # Another employee's task: out of scope.
    other = org["e1"].onboarding_tasks.get(title="Read the employee handbook")
    assert client.post(task_url(other, "complete")).status_code == 404
    assert client.get(task_url(other)).status_code == 404
    other.refresh_from_db()
    assert other.is_done is False


# --- F07 scope: T-15, D-32, HM team, Payroll ---------------------------------------------------------


def test_T15_employee_cannot_see_another_employee(org):
    client = as_(org["e1"])
    assert client.get(emp_url(org["e2"])).status_code == 404
    assert client.patch(emp_url(org["e2"]), {"phone": "1"}, format="json").status_code == 404
    listing = client.get(EMPLOYEES).data
    assert [e["id"] for e in listing["results"]] == [org["e1"].pk]


def test_employee_reads_own_record_and_me_endpoints(org):
    client = as_(org["e1"])
    detail = client.get(emp_url(org["e1"]))
    assert detail.status_code == 200
    assert detail.data["base_salary"] == "1200.00"
    assert detail.data["onboarding"] == {"done": 0, "total": 6, "required_done": 0, "required_total": 6}
    assert detail.data["hiring"] is None
    assert client.get(ME).data["employee_id"] == org["e1"].pk
    me_employee = client.get(ME_EMPLOYEE)
    assert me_employee.status_code == 200 and me_employee.data["id"] == org["e1"].pk


def test_me_employee_is_404_without_employee_record(auth_client):
    client, _ = auth_client(Role.EMPLOYEE)
    assert client.get(ME_EMPLOYEE).status_code == 404
    assert client.get(ME).data["employee_id"] is None


@pytest.mark.parametrize(
    "body",
    [{"base_salary": "9999.00"}, {"department": "dep"}, {"manager": None}, {"job_title": "CEO"}, {"status": "active"}],
)
def test_T16_employee_cannot_change_protected_fields(org, body):
    if body.get("department") == "dep":
        body = {"department": DepartmentFactory().pk}
    before = Employee.objects.values().get(pk=org["e1"].pk)
    res = as_(org["e1"]).patch(emp_url(org["e1"]), body, format="json")
    assert res.status_code == 400
    assert res.data["error"]["code"] == "validation_error"
    assert set(res.data["error"]["fields"]) == set(body)
    assert Employee.objects.values().get(pk=org["e1"].pk) == before


def test_employee_updates_own_phone_and_address(org):
    res = as_(org["e1"]).patch(
        emp_url(org["e1"]), {"phone": "+254 700 000 999", "address": "Fictional St 1"}, format="json"
    )
    assert res.status_code == 200, res.content
    assert (res.data["phone"], res.data["address"]) == ("+254 700 000 999", "Fictional St 1")
    entry = AuditLog.objects.get(action="employee.updated", entity_id=str(org["e1"].pk))
    assert entry.changes == {"phone": ["", "+254 700 000 999"], "address": ["", "Fictional St 1"]}


def test_hm_sees_team_and_self_only_and_salary_only_for_self(org):
    client = as_(org["m1"])
    listing = client.get(EMPLOYEES).data
    assert {e["id"] for e in listing["results"]} == {org["m1"].pk, org["e1"].pk}
    team_member = client.get(emp_url(org["e1"]))
    assert team_member.status_code == 200
    assert team_member.data["base_salary"] is None  # D-28
    own = client.get(emp_url(org["m1"]))
    assert own.status_code == 200 and own.data["base_salary"] == "2400.00"
    # Ownership isolation (BR-33): manager2's report and the HR record are out of scope.
    assert client.get(emp_url(org["e2"])).status_code == 404
    assert client.get(emp_url(org["hr"])).status_code == 404


def test_hm_patches_own_phone_but_not_team_member(org):
    client = as_(org["m1"])
    assert client.patch(emp_url(org["m1"]), {"phone": "0700"}, format="json").status_code == 200
    assert client.patch(emp_url(org["e1"]), {"phone": "0700"}, format="json").status_code == 403
    assert client.patch(emp_url(org["m1"]), {"base_salary": "1.00"}, format="json").status_code == 400


def test_payroll_reads_all_with_salary_and_edits_only_own_contact(org):
    client = as_(org["payroll"])
    listing = client.get(EMPLOYEES, {"page_size": 100}).data
    assert listing["count"] == 6
    assert all(e["base_salary"] is not None for e in listing["results"])
    assert client.patch(emp_url(org["payroll"]), {"address": "Fictional Rd"}, format="json").status_code == 200
    other = client.patch(emp_url(org["e1"]), {"address": "x"}, format="json")
    assert other.status_code == 403
    assert other.data["error"]["code"] == "forbidden"
    assert client.post(EMPLOYEES, {}, format="json").status_code == 403


@pytest.mark.parametrize("actor", ["m1", "e1", "payroll"])
def test_only_hr_creates_employees(org, actor):
    assert as_(org[actor]).post(EMPLOYEES, {}, format="json").status_code == 403


def test_D27_no_delete(org):
    assert as_(org["hr"]).delete(emp_url(org["e1"])).status_code == 405
    assert Employee.objects.filter(pk=org["e1"].pk).exists()


# --- HR: create, update, search ----------------------------------------------------------------------


def test_hr_creates_employee_with_temp_password(org):
    res = as_(org["hr"]).post(
        EMPLOYEES,
        {
            "full_name": "Fictional Hire",
            "email": "Fictional.Hire@Example.com",
            "role": Role.PAYROLL_OFFICER,
            "department": org["e1"].department_id,
            "manager": org["hr"].pk,
            "job_title": "Payroll Clerk",
            "hire_date": str(business_today() + timedelta(days=7)),
            "base_salary": "800.00",
            "company": CompanyFactory(slug="horizon").pk,  # ignored (BR-37)
        },
        format="json",
    )
    assert res.status_code == 201, res.content
    assert res.data["temp_password"]
    assert res.data["status"] == EmployeeStatus.ONBOARDING
    assert res.data["onboarding"]["total"] == 6
    employee = Employee.objects.select_related("user").get(pk=res.data["id"])
    assert employee.company_id == org["hr"].company_id
    assert (employee.user.email, employee.user.role) == ("fictional.hire@example.com", Role.PAYROLL_OFFICER)
    assert employee.user.must_change_password is True
    # The password is not shown again.
    assert "temp_password" not in as_(org["hr"]).get(emp_url(employee)).data


def test_hr_create_with_email_of_existing_employee_is_409(org):
    res = as_(org["hr"]).post(
        EMPLOYEES,
        {
            "full_name": "Dup",
            "email": org["e1"].user.email,
            "department": org["e1"].department_id,
            "job_title": "x",
            "hire_date": str(business_today()),
            "base_salary": "500.00",
        },
        format="json",
    )
    assert res.status_code == 409
    assert res.data["error"]["code"] == "email_in_use"


def test_hr_updates_allowed_fields_and_audits(org):
    new_dept = DepartmentFactory()
    res = as_(org["hr"]).patch(
        emp_url(org["e1"]),
        {"base_salary": "1300.00", "department": new_dept.pk, "manager": org["m2"].pk, "job_title": "Senior"},
        format="json",
    )
    assert res.status_code == 200, res.content
    assert (res.data["base_salary"], res.data["department"], res.data["manager"]) == ("1300.00", new_dept.pk, org["m2"].pk)
    entry = AuditLog.objects.get(action="employee.updated", entity_id=str(org["e1"].pk))
    assert entry.changes["base_salary"] == ["1200.00", "1300.00"]


@pytest.mark.parametrize("body", [{"status": "active"}, {"employee_no": "X-1"}, {"email": "a@b.c"}])
def test_hr_cannot_patch_status_employee_no_or_email(org, body):
    res = as_(org["hr"]).patch(emp_url(org["e1"]), body, format="json")
    assert res.status_code == 400
    assert set(res.data["error"]["fields"]) == set(body)


def test_hr_can_patch_own_record_with_hr_set(org):
    res = as_(org["hr"]).patch(emp_url(org["hr"]), {"job_title": "Head of People"}, format="json")
    assert res.status_code == 200 and res.data["job_title"] == "Head of People"


def test_employee_cannot_be_own_manager(org):
    res = as_(org["hr"]).patch(emp_url(org["e1"]), {"manager": org["e1"].pk}, format="json")
    assert res.status_code == 400
    assert "manager" in res.data["error"]["fields"]


def test_search_and_filters(org):
    hr = as_(org["hr"])
    by_no = hr.get(EMPLOYEES, {"search": org["e2"].employee_no}).data
    assert [e["id"] for e in by_no["results"]] == [org["e2"].pk]
    by_email = hr.get(EMPLOYEES, {"search": org["e1"].user.email}).data
    assert [e["id"] for e in by_email["results"]] == [org["e1"].pk]
    team = hr.get(EMPLOYEES, {"manager": org["m1"].pk}).data
    assert [e["id"] for e in team["results"]] == [org["e1"].pk]
    dept = hr.get(EMPLOYEES, {"department": org["e2"].department_id}).data
    assert [e["id"] for e in dept["results"]] == [org["e2"].pk]
    assert hr.get(EMPLOYEES, {"status": "active"}).data["count"] == 0
    assert hr.get(EMPLOYEES, {"status": "onboarding"}).data["count"] == 6


def test_detail_shows_hiring_link_for_hr_and_hm(org):
    offer = sent_offer()
    job = offer.application.job
    job.hiring_manager = org["m1"].user
    job.save()
    as_(org["hr"]).post(offer_url(offer, "accept"))
    employee = Employee.objects.get(offer=offer)
    expected = {"offer": offer.pk, "application": offer.application_id, "job": job.pk}
    assert as_(org["hr"]).get(emp_url(employee)).data["hiring"] == expected
    assert as_(org["m1"]).get(emp_url(employee)).data["hiring"] == expected  # m1's team now


# --- tenancy: T-39, T-40 ------------------------------------------------------------------------------


def test_T39_other_company_employees_and_tasks_are_404(org):
    horizon = CompanyFactory(slug="horizon", name="Horizon Logistics")
    horizon_hr = hire(Role.HR_ADMIN, company=horizon)
    client = as_(horizon_hr)
    listing = client.get(EMPLOYEES).data
    assert [e["id"] for e in listing["results"]] == [horizon_hr.pk]
    assert client.get(emp_url(org["e1"])).status_code == 404
    assert client.patch(emp_url(org["e1"]), {"phone": "1"}, format="json").status_code == 404
    task = org["e1"].onboarding_tasks.first()
    assert client.post(task_url(task, "complete")).status_code == 404
    assert client.get(TASKS, {"employee": org["e1"].pk}).data["count"] == 0


@pytest.mark.parametrize("field", ["department", "manager"])
def test_T40_cross_tenant_fk_ids_are_400(org, field):
    horizon = CompanyFactory(slug="horizon", name="Horizon Logistics")
    foreign = hire(company=horizon)
    value = foreign.department_id if field == "department" else foreign.pk
    hr = as_(org["hr"])
    patch = hr.patch(emp_url(org["e1"]), {field: value}, format="json")
    assert patch.status_code == 400 and field in patch.data["error"]["fields"]
    create = hr.post(
        EMPLOYEES,
        {
            "full_name": "X",
            "email": "x.fictional@example.com",
            "department": org["e1"].department_id,
            "job_title": "x",
            "hire_date": str(business_today()),
            "base_salary": "500.00",
            field: value,
        },
        format="json",
    )
    assert create.status_code == 400 and field in create.data["error"]["fields"]


# --- seed (D-12, D-31) --------------------------------------------------------------------------------


def test_seed_gives_every_demo_user_an_employee_and_is_idempotent():
    call_command("seed_demo", stdout=io.StringIO())
    counts = (Employee.objects.count(), OnboardingTask.objects.count(), AuditLog.objects.count())
    call_command("seed_demo", stdout=io.StringIO())
    assert (Employee.objects.count(), OnboardingTask.objects.count(), AuditLog.objects.count()) == counts

    assert not User.objects.filter(employee__isnull=True, is_superuser=False).exists()
    assert Employee.objects.filter(company__slug="omniteckno").count() == 11  # S5: + former employee
    assert Employee.objects.filter(company__slug="horizon").count() == 2
    onboarding = Employee.objects.get(status=EmployeeStatus.ONBOARDING)
    assert onboarding.onboarding_tasks.filter(completed_at__isnull=False).count() == 2
    assert Employee.objects.filter(status=EmployeeStatus.ACTIVE).count() == 10
    # S5 seed: Peter is being offboarded; the former employee left on 30 Sep 2026.
    assert Employee.objects.get(status=EmployeeStatus.OFFBOARDING).user.email == "peter@omnihr.demo"
    assert Employee.objects.get(status=EmployeeStatus.TERMINATED).user.email == "samuel.former@omnihr.demo"
    faith = Employee.objects.get(user__email="employee@omnihr.demo")
    assert faith.manager.user.email == "manager@omnihr.demo"
    assert Employee.objects.get(user__email="manager@omnihr.demo").manager.user.email == "hr@omnihr.demo"
    assert all(500 <= e.base_salary <= 2500 for e in Employee.objects.all())
    assert Offer.objects.filter(status=OfferStatus.SENT).exists()  # left for the Swagger demo


# --- D-58 / T-42: HR re-opens a completed onboarding task ---------------------------------------------

REASON = {"reason": "Contract was signed on the wrong template"}


def _complete_all(employee, hr_client):
    for task in employee.onboarding_tasks.all():
        assert hr_client.post(task_url(task, "complete")).status_code == 200


def test_T42_reopen_clears_completion_drops_progress_and_keeps_employee_active(org):
    hr = as_(org["hr"])
    employee = org["e1"]
    _complete_all(employee, hr)
    employee.refresh_from_db()
    assert employee.status == EmployeeStatus.ACTIVE
    task = employee.onboarding_tasks.order_by("id").first()
    completed_by = task.completed_by_id

    res = hr.post(task_url(task, "reopen"), REASON, format="json")
    assert res.status_code == 200, res.content
    assert res.data["is_done"] is False
    assert res.data["completed_at"] is None and res.data["completed_by"] is None
    assert res.data["can_complete"] is True and res.data["can_reopen"] is False

    progress = hr.get(emp_url(employee)).data["onboarding"]
    assert (progress["required_done"], progress["required_total"]) == (5, 6)
    # Employee status, account and leave are untouched (D-58).
    employee.refresh_from_db()
    assert employee.status == EmployeeStatus.ACTIVE
    assert employee.user.is_active
    entry = AuditLog.objects.get(action="onboarding_task.reopened", entity_id=str(task.pk))
    assert entry.changes["reason"] == REASON["reason"]
    assert entry.changes["completed_by"] == [completed_by, None]
    assert entry.actor == org["hr"].user

    # Completing it again works and does not re-run the onboarding → active transition.
    assert hr.post(task_url(task, "complete")).status_code == 200
    assert AuditLog.objects.filter(action="employee.active", entity_id=str(employee.pk)).count() == 1


def test_reopen_while_still_onboarding_keeps_onboarding(org):
    hr = as_(org["hr"])
    task = org["e1"].onboarding_tasks.first()
    hr.post(task_url(task, "complete"))
    assert hr.post(task_url(task, "reopen"), REASON, format="json").status_code == 200
    org["e1"].refresh_from_db()
    assert org["e1"].status == EmployeeStatus.ONBOARDING


@pytest.mark.parametrize("actor", ["e1", "m1"])
def test_reopen_is_hr_only(org, actor):
    task = org["e1"].onboarding_tasks.filter(owner_role=OwnerRole.EMPLOYEE).first()
    as_(org["hr"]).post(task_url(task, "complete"))
    res = as_(org[actor]).post(task_url(task, "reopen"), REASON, format="json")
    assert res.status_code == 403
    task.refresh_from_db()
    assert task.is_done
    assert as_(org[actor]).get(task_url(task)).data["can_reopen"] is False


def test_reopen_out_of_scope_is_404_before_the_role_check(org):
    task = org["e1"].onboarding_tasks.first()
    as_(org["hr"]).post(task_url(task, "complete"))
    assert as_(org["e2"]).post(task_url(task, "reopen"), REASON, format="json").status_code == 404


def test_reopen_of_an_open_task_is_409(org):
    task = org["e1"].onboarding_tasks.first()
    res = as_(org["hr"]).post(task_url(task, "reopen"), REASON, format="json")
    assert res.status_code == 409
    assert res.data["error"]["code"] == "task_not_completed"


@pytest.mark.parametrize("body", [{}, {"reason": ""}, {"reason": "  oops  "}])
def test_reopen_needs_a_reason_of_5_characters(org, body):
    hr = as_(org["hr"])
    task = org["e1"].onboarding_tasks.first()
    hr.post(task_url(task, "complete"))
    res = hr.post(task_url(task, "reopen"), body, format="json")
    assert res.status_code == 400
    assert "reason" in res.data["error"]["fields"]
    task.refresh_from_db()
    assert task.is_done
    assert not AuditLog.objects.filter(action="onboarding_task.reopened").exists()


def test_reopen_for_a_terminated_employee_is_409(org):
    hr = as_(org["hr"])
    task = org["e1"].onboarding_tasks.first()
    hr.post(task_url(task, "complete"))
    Employee.objects.filter(pk=org["e1"].pk).update(status=EmployeeStatus.TERMINATED)
    res = hr.post(task_url(task, "reopen"), REASON, format="json")
    assert res.status_code == 409
    assert res.data["error"]["code"] == "employee_not_eligible"
    assert hr.get(task_url(task)).data["can_reopen"] is False


def test_reopen_task_of_another_company_is_404(org):
    hr = as_(org["hr"])
    task = org["e1"].onboarding_tasks.first()
    hr.post(task_url(task, "complete"))
    horizon_hr = hire(Role.HR_ADMIN, company=CompanyFactory(slug="horizon", name="Horizon Logistics"))
    assert as_(horizon_hr).post(task_url(task, "reopen"), REASON, format="json").status_code == 404
