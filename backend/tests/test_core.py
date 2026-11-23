"""Error format (SPEC §8), health endpoint, OpenAPI, seed_demo."""

import pytest
from django.core.management import call_command
from django.db.utils import OperationalError
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.core.exceptions import BusinessRuleError, exception_handler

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

    assert User.objects.count() == 4
    assert sorted(User.objects.values_list("role", flat=True)) == sorted(Role.values)
    out = capsys.readouterr().out
    assert "Demo@12345" in out and "hr@omnihr.demo" in out

    for user in User.objects.all():
        assert user.check_password("Demo@12345")
        assert user.must_change_password is False
    res = APIClient().post(
        LOGIN_URL, {"email": "hr@omnihr.demo", "password": "Demo@12345"}, format="json"
    )
    assert res.status_code == 200
