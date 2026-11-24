"""D-23: users lookup (GET users/) and the applications `created_from` filter.
BR-33 (role → 403), BR-37 (tenant isolation)."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.accounts.models import Role
from apps.recruitment.models import Application

from .factories import ApplicationFactory, CompanyFactory, JobFactory, UserFactory, default_company

pytestmark = pytest.mark.django_db

USERS = "/api/v1/users/"
APPLICATIONS = "/api/v1/applications/"


def ids(res):
    return {row["id"] for row in res.data["results"]}


@pytest.mark.parametrize("role", [Role.HR_ADMIN, Role.HIRING_MANAGER])
def test_hr_and_hiring_manager_can_list(auth_client, role):
    client, user = auth_client(role)
    res = client.get(USERS)
    assert res.status_code == 200
    row = next(r for r in res.data["results"] if r["id"] == user.pk)
    assert set(row) == {"id", "full_name", "role"}
    assert {"count", "next", "previous", "results"} <= set(res.data)


@pytest.mark.parametrize("role", [Role.EMPLOYEE, Role.PAYROLL_OFFICER])
def test_other_roles_get_403(auth_client, role):
    client, _ = auth_client(role)
    res = client.get(USERS)
    assert res.status_code == 403
    assert res.data["error"]["code"] == "forbidden"


def test_anonymous_gets_401(api_client):
    assert api_client.get(USERS).status_code == 401


def test_other_company_users_never_listed(auth_client):
    client, user = auth_client(Role.HR_ADMIN)
    horizon = CompanyFactory(slug="horizon-test", name="Horizon Test")
    outsider = UserFactory(company=horizon, role=Role.HIRING_MANAGER, full_name="Zed Outsider")
    colleague = UserFactory(company=user.company, role=Role.HIRING_MANAGER)

    res = client.get(USERS, {"page_size": 100})
    assert colleague.pk in ids(res)
    assert outsider.pk not in ids(res)
    assert client.get(USERS, {"search": "Outsider"}).data["count"] == 0
    assert client.get(f"{USERS}{outsider.pk}/").status_code == 404


def test_inactive_users_excluded(auth_client):
    client, user = auth_client(Role.HR_ADMIN)
    gone = UserFactory(company=user.company, role=Role.HIRING_MANAGER, is_active=False)
    assert gone.pk not in ids(client.get(USERS, {"page_size": 100}))
    assert client.get(f"{USERS}{gone.pk}/").status_code == 404


def test_role_filter_accepts_several_roles(auth_client):
    client, hr = auth_client(Role.HR_ADMIN)
    hm = UserFactory(company=hr.company, role=Role.HIRING_MANAGER)
    emp = UserFactory(company=hr.company, role=Role.EMPLOYEE)
    pay = UserFactory(company=hr.company, role=Role.PAYROLL_OFFICER)

    res = client.get(USERS, {"role": [Role.HR_ADMIN, Role.HIRING_MANAGER], "page_size": 100})
    assert res.status_code == 200
    assert {hr.pk, hm.pk} <= ids(res)
    assert not {emp.pk, pay.pk} & ids(res)
    assert {r["role"] for r in res.data["results"]} <= {Role.HR_ADMIN, Role.HIRING_MANAGER}

    assert client.get(USERS, {"role": "NOPE"}).status_code == 400


def test_search_by_full_name(auth_client):
    client, hr = auth_client(Role.HR_ADMIN)
    match = UserFactory(company=hr.company, role=Role.HIRING_MANAGER, full_name="Wanjiru Kamau")
    UserFactory(company=hr.company, role=Role.HIRING_MANAGER, full_name="Otieno Odhiambo")
    assert ids(client.get(USERS, {"search": "wanjiru"})) == {match.pk}


def test_applications_created_from_filter(auth_client):
    client, _ = auth_client(Role.HR_ADMIN)
    job = JobFactory(company=default_company())
    recent = ApplicationFactory(job=job)
    old = ApplicationFactory(job=job)
    Application.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=10))

    since = (timezone.localdate() - timedelta(days=6)).isoformat()
    res = client.get(APPLICATIONS, {"created_from": since})
    assert res.status_code == 200
    assert ids(res) == {recent.pk}

    today = timezone.localdate().isoformat()
    assert ids(client.get(APPLICATIONS, {"created_from": today})) == {recent.pk}
    assert client.get(APPLICATIONS, {"created_from": "not-a-date"}).status_code == 400
