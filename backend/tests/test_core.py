"""Error format (SPEC §8), health endpoint, OpenAPI, seed_demo."""

import pytest
from django.core.management import call_command
from django.db import models
from django.db.utils import OperationalError
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.core.exceptions import BusinessRuleError, exception_handler
from apps.organization.models import Company

from .conftest import LOGIN_URL

pytestmark = pytest.mark.django_db


# --- error format ----------------------------------------------------------------------------------


def test_validation_error_uses_single_error_format(db):
    res = APIClient().post(LOGIN_URL, {"password": "x"}, format="json")
    assert res.status_code == 400
    error = res.data["error"]
    assert error["code"] == "validation_error"
    assert isinstance(error["message"], str) and error["message"]
    assert error["fields"]["email"] == ["This field is required."]
    assert set(res.data) == {"error"}


def test_invalid_email_field_error(db):
    res = APIClient().post(LOGIN_URL, {"email": "not-an-email", "password": "x"}, format="json")
    assert res.status_code == 400
    assert "email" in res.data["error"]["fields"]


def test_malformed_json_is_400_with_format(db):
    res = APIClient().post(LOGIN_URL, "{bad json", content_type="application/json")
    assert res.status_code == 400
    assert res.data["error"]["code"] == "parse_error"


def test_not_found_uses_error_format(auth_client):
    client, _ = auth_client(Role.HR_ADMIN)
    res = client.get("/api/v1/audit-logs/999999/")
    assert res.status_code == 404
    assert res.data["error"]["code"] == "not_found"
    assert res.data["error"]["fields"] == {}


def test_method_not_allowed_uses_error_format(auth_client):
    client, _ = auth_client()
    res = client.post("/api/v1/me/")
    assert res.status_code == 405
    assert res.data["error"]["code"] == "method_not_allowed"


def test_business_rule_error_format():
    exc = BusinessRuleError(
        "insufficient_balance",
        "Requested 5 days but only 3 are available.",
        fields={"end_date": ["Exceeds available balance."]},
    )
    res = exception_handler(exc, {})
    assert res.status_code == 409
    assert res.data == {
        "error": {
            "code": "insufficient_balance",
            "message": "Requested 5 days but only 3 are available.",
            "fields": {"end_date": ["Exceeds available balance."]},
        }
    }


def test_business_rule_error_custom_status():
    res = exception_handler(BusinessRuleError("payroll_locked", "Locked.", status=423), {})
    assert res.status_code == 423
    assert res.data["error"]["fields"] == {}


# --- health ----------------------------------------------------------------------------------------


def test_health_ok():
    res = APIClient().get("/health/")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "db": "ok"}


def test_health_reports_db_failure(monkeypatch):
    def broken_cursor(*args, **kwargs):
        raise OperationalError("db down")

    monkeypatch.setattr("apps.core.views.connection.cursor", broken_cursor)
    res = APIClient().get("/health/")
    assert res.status_code == 503
    assert res.json() == {"status": "error", "db": "error"}


# --- OpenAPI ---------------------------------------------------------------------------------------


def test_openapi_schema_lists_auth_endpoints():
    res = APIClient().get("/api/v1/schema/", {"format": "json"})
    assert res.status_code == 200
    paths = res.json()["paths"]
    for path in (
        "/api/v1/auth/login/",
        "/api/v1/auth/refresh/",
        "/api/v1/auth/logout/",
        "/api/v1/auth/change-password/",
        "/api/v1/auth/csrf/",
        "/api/v1/me/",
        "/api/v1/audit-logs/",
    ):
        assert path in paths, path


def test_swagger_ui_is_served():
    assert APIClient().get("/api/v1/docs/").status_code == 200


# --- seed_demo -------------------------------------------------------------------------------------


def test_seed_demo_is_idempotent(capsys):
    call_command("seed_demo")
    call_command("seed_demo")

    # S2: + 5 Omni employees + 1 Horizon employee; S5: + 1 former employee (inactive, offboarded).
    assert User.objects.count() == 13
    assert User.objects.filter(is_active=False).values_list("email", flat=True).get() == "samuel.former@omnihr.demo"
    assert Company.objects.count() == 2
    omni = Company.objects.get(slug="omniteckno")
    horizon = Company.objects.get(slug="horizon")
    assert (omni.name, horizon.name) == ("OmniTeckno", "Horizon Logistics")
    assert sorted(omni.users.values_list("role", flat=True)) == sorted(
        # manager + manager2 (ownership isolation demo); S2 adds 5 employees
        [*Role.values, Role.HIRING_MANAGER, *[Role.EMPLOYEE] * 6]
    )
    assert omni.users.filter(email="manager2@omnihr.demo", role=Role.HIRING_MANAGER).exists()
    assert sorted(horizon.users.values_list("email", "role")) == [
        ("employee@horizon.demo", Role.EMPLOYEE),
        ("hr@horizon.demo", Role.HR_ADMIN),
    ]
    out = capsys.readouterr().out
    assert "Demo@12345" in out and "hr@omnihr.demo" in out and "hr@horizon.demo" in out

    for user in User.objects.filter(is_active=True):  # the demo logins
        assert user.check_password("Demo@12345")
        assert user.must_change_password is False
    res = APIClient().post(
        LOGIN_URL, {"email": "hr@omnihr.demo", "password": "Demo@12345"}, format="json"
    )
    assert res.status_code == 200


def _seed_states(out: str) -> dict[str, str]:
    """email → status column of the seed_demo table."""
    states = {}
    for line in out.splitlines():
        for state in ("password reset", "created", "exists"):
            if line.endswith(state) and "@" in line:
                states[next(w for w in line.split() if "@" in w)] = state
    return states


def test_seed_demo_keeps_existing_passwords_by_default(capsys):
    call_command("seed_demo")
    assert set(_seed_states(capsys.readouterr().out).values()) == {"created"}

    hr = User.objects.get(email="hr@omnihr.demo")
    hr.set_password("My-Own#Pass-2026")
    hr.save()

    call_command("seed_demo")
    out = capsys.readouterr().out
    states = _seed_states(out)
    assert len(states) == 12 and set(states.values()) == {"exists"}
    assert "Demo@12345" not in out  # nothing was set, so no password is printed
    hr.refresh_from_db()
    assert hr.check_password("My-Own#Pass-2026")


def test_seed_demo_reset_passwords_flag(capsys):
    call_command("seed_demo")
    hr = User.objects.get(email="hr@omnihr.demo")
    hr.set_password("My-Own#Pass-2026")
    hr.save()
    capsys.readouterr()

    call_command("seed_demo", "--reset-passwords")
    states = _seed_states(capsys.readouterr().out)
    assert len(states) == 12 and set(states.values()) == {"password reset"}
    for user in User.objects.filter(is_active=True):  # the offboarded former employee cannot log in
        assert user.check_password("Demo@12345")


def test_seed_demo_recruitment_data_is_idempotent(capsys):
    from apps.organization.models import Department
    from apps.recruitment.models import Application, Candidate, Job

    call_command("seed_demo")
    call_command("seed_demo")
    omni = Company.objects.get(slug="omniteckno")
    horizon = Company.objects.get(slug="horizon")

    assert Department.objects.filter(company=omni).count() == 4  # S2 adds Management
    jobs = Job.objects.filter(company=omni)
    assert sorted(jobs.values_list("status", flat=True)) == sorted(
        ["open", "open", "pending_approval", "draft", "closed", "rejected"]
    )
    managers = set(jobs.values_list("hiring_manager__email", flat=True))
    assert managers == {"manager@omnihr.demo", "manager2@omnihr.demo"}
    assert Candidate.objects.filter(company=omni).count() == 20
    omni_apps = Application.objects.filter(company=omni)
    assert omni_apps.count() == 30
    assert {"applied", "screening", "interview", "rejected"} <= set(omni_apps.values_list("status", flat=True))
    for application in omni_apps:
        with application.cv_file.open("rb") as handle:
            assert handle.read(5) == b"%PDF-"

    # D-26 demo interview: scheduled, already started, on an application in `interview`; created once.
    from apps.recruitment.models import Interview

    started = Interview.objects.filter(company=omni, status="scheduled", scheduled_at__lte=timezone.now())
    assert started.count() == 1
    assert started.get().application.status == "interview"

    assert Job.objects.filter(company=horizon, status="open").count() == 1
    assert Application.objects.filter(company=horizon).count() == 2
    # every application belongs to the company of its job and candidate
    assert not Application.objects.exclude(company=models.F("job__company")).exists()
    assert not Application.objects.exclude(company=models.F("candidate__company")).exists()
