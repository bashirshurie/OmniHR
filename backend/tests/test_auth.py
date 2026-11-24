"""X01 / BR-34: login, throttle (T-32), refresh rotation (T-34), logout (T-33), CSRF, change-password."""

import json

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.audit.models import AuditLog

from .conftest import CSRF_URL, LOGIN_URL, csrf_headers, login
from .factories import DEFAULT_PASSWORD

REFRESH_URL = "/api/v1/auth/refresh/"
LOGOUT_URL = "/api/v1/auth/logout/"
CHANGE_PW_URL = "/api/v1/auth/change-password/"

pytestmark = pytest.mark.django_db


# --- login ----------------------------------------------------------------------------------------


def test_login_returns_access_in_body_and_refresh_in_httponly_cookie(make_user):
    user = make_user(Role.HR_ADMIN)
    client = APIClient()

    res = login(client, user)

    assert res.status_code == 200
    assert res.data["access"]
    assert "refresh" not in res.data
    assert res.data["user"] == {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": "HR_ADMIN",
        "must_change_password": False,
        "company": {"id": user.company.id, "name": user.company.name, "slug": user.company.slug},
        "employee_id": None,
    }
    cookie = res.cookies["refresh"]
    assert cookie.value
    assert cookie["httponly"] is True
    assert cookie["samesite"] == "Strict"
    assert cookie["path"] == "/api/v1/auth/"
    assert not cookie["secure"]  # dev/test; prod.py sets REFRESH_COOKIE_SECURE=True
    csrf = res.cookies["csrftoken"]
    assert csrf.value and not csrf["httponly"]  # SPA must be able to read it


def test_login_is_case_insensitive_on_email(make_user):
    user = make_user(email="Mixed.Case@OmniHR.test")
    res = APIClient().post(
        LOGIN_URL, {"email": "MIXED.case@omnihr.TEST", "password": DEFAULT_PASSWORD}, format="json"
    )
    assert res.status_code == 200
    assert res.data["user"]["id"] == user.id


def test_login_wrong_password_401_and_audited_without_password(make_user):
    user = make_user()
    res = login(APIClient(), user, password="Wrong-Secret-999", HTTP_X_FORWARDED_FOR="203.0.113.9")

    assert res.status_code == 401
    assert res.data["error"]["code"] == "invalid_credentials"

    entry = AuditLog.objects.get(action="auth.login_failed")
    assert entry.actor is None
    assert entry.entity == "User"
    assert entry.entity_id == str(user.id)
    assert entry.changes == {"email": user.email}
    assert entry.ip == "203.0.113.9"
    assert "Wrong-Secret-999" not in json.dumps(entry.changes)


def test_login_unknown_email_is_audited(db):
    res = APIClient().post(
        LOGIN_URL, {"email": "nobody@omnihr.test", "password": "whatever-123"}, format="json"
    )
    assert res.status_code == 401
    entry = AuditLog.objects.get(action="auth.login_failed")
    assert entry.entity_id == ""
    assert entry.changes == {"email": "nobody@omnihr.test"}


def test_inactive_user_cannot_login(make_user):
    user = make_user(is_active=False)
    assert login(APIClient(), user).status_code == 401


def test_successful_login_is_audited(make_user):
    user = make_user()
    login(APIClient(), user, HTTP_X_FORWARDED_FOR="198.51.100.20")
    entry = AuditLog.objects.get(action="auth.login")
    assert entry.actor == user
    assert entry.ip == "198.51.100.20"


def test_stale_bearer_header_does_not_break_login(make_user):
    user = make_user()
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION="Bearer not-a-real-token")
    assert login(client, user).status_code == 200


# --- T-32 throttle ---------------------------------------------------------------------------------


def test_D40_tests_use_the_production_login_rate_whatever_env_says():
    from django.conf import settings

    assert settings.LOGIN_THROTTLE_RATE == "5/min"
    assert settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["login"] == "5/min"


def test_T32_sixth_login_in_a_minute_is_throttled(make_user):
    user = make_user()
    client = APIClient()
    for _ in range(5):
        assert login(client, user, password="bad-password-1").status_code == 401

    res = login(client, user)  # even the right password is refused now

    assert res.status_code == 429
    assert res.data["error"]["code"] == "throttled"
    assert "Retry-After" in res.headers


def test_throttle_is_per_client_ip_from_x_forwarded_for(make_user):
    """Behind Nginx REMOTE_ADDR is always 127.0.0.1; the client IP comes from X-Forwarded-For."""
    user = make_user()
    client = APIClient()
    ip_a = {"HTTP_X_FORWARDED_FOR": "203.0.113.5", "REMOTE_ADDR": "127.0.0.1"}
    ip_b = {"HTTP_X_FORWARDED_FOR": "198.51.100.7", "REMOTE_ADDR": "127.0.0.1"}

    for _ in range(5):
        assert login(client, user, password="bad-password-1", **ip_a).status_code == 401
    assert login(client, user, **ip_a).status_code == 429

    # A different client behind the same proxy is not affected.
    assert login(client, user, **ip_b).status_code == 200


def test_throttle_uses_the_address_appended_by_the_proxy(make_user):
    """With NUM_PROXIES=1 a spoofed left-most X-Forwarded-For entry is ignored."""
    user = make_user()
    client = APIClient()
    for i in range(5):
        spoofed = {"HTTP_X_FORWARDED_FOR": f"10.0.0.{i}, 203.0.113.5"}
        assert login(client, user, password="bad-password-1", **spoofed).status_code == 401
    assert login(client, user, HTTP_X_FORWARDED_FOR="10.9.9.9, 203.0.113.5").status_code == 429


# --- refresh / rotation (T-34) ---------------------------------------------------------------------


def _logged_in_csrf_client(user):
    client = APIClient(enforce_csrf_checks=True)
    res = login(client, user)
    assert res.status_code == 200
    return client, res


def test_refresh_rotates_tokens(make_user):
    user = make_user()
    client, login_res = _logged_in_csrf_client(user)
    old_refresh = login_res.cookies["refresh"].value

    res = client.post(REFRESH_URL, **csrf_headers(client))

    assert res.status_code == 200
    assert res.data["access"]
    assert res.data["user"]["id"] == user.id
    assert res.cookies["refresh"].value != old_refresh


def test_T34_old_refresh_after_rotation_is_401(make_user):
    user = make_user()
    client, login_res = _logged_in_csrf_client(user)
    old_refresh = login_res.cookies["refresh"].value
    assert client.post(REFRESH_URL, **csrf_headers(client)).status_code == 200

    client.cookies["refresh"] = old_refresh
    res = client.post(REFRESH_URL, **csrf_headers(client))

    assert res.status_code == 401
    assert res.data["error"]["code"] == "token_not_valid"


def test_refresh_without_csrf_header_is_403(make_user):
    user = make_user()
    client, _ = _logged_in_csrf_client(user)

    res = client.post(REFRESH_URL)

    assert res.status_code == 403
    assert res.data["error"]["code"] == "csrf_failed"


def test_refresh_with_wrong_csrf_header_is_403(make_user):
    user = make_user()
    client, _ = _logged_in_csrf_client(user)
    res = client.post(REFRESH_URL, HTTP_X_CSRFTOKEN="x" * 64)
    assert res.status_code == 403
    assert res.data["error"]["code"] == "csrf_failed"


def test_refresh_without_cookie_is_401(db):
    client = APIClient(enforce_csrf_checks=True)
    res = client.post(REFRESH_URL, **csrf_headers(client))
    assert res.status_code == 401
    assert res.data["error"]["code"] == "token_not_valid"


# --- logout (T-33) ---------------------------------------------------------------------------------


def test_T33_refresh_after_logout_is_401(make_user):
    user = make_user()
    client, login_res = _logged_in_csrf_client(user)
    refresh_value = login_res.cookies["refresh"].value

    res = client.post(LOGOUT_URL, **csrf_headers(client))
    assert res.status_code == 204
    assert res.cookies["refresh"].value == ""  # cookie cleared

    client.cookies["refresh"] = refresh_value  # replay the stolen/old cookie
    res = client.post(REFRESH_URL, **csrf_headers(client))
    assert res.status_code == 401
    assert res.data["error"]["code"] == "token_not_valid"
    assert AuditLog.objects.filter(action="auth.logout", actor=user).exists()


def test_logout_without_csrf_header_is_403(make_user):
    user = make_user()
    client, _ = _logged_in_csrf_client(user)
    res = client.post(LOGOUT_URL)
    assert res.status_code == 403
    assert res.data["error"]["code"] == "csrf_failed"


def test_logout_without_cookie_is_idempotent(db):
    client = APIClient(enforce_csrf_checks=True)
    assert client.post(LOGOUT_URL, **csrf_headers(client)).status_code == 204


# --- CSRF endpoint ---------------------------------------------------------------------------------


def test_csrf_endpoint_sets_readable_cookie(db):
    res = APIClient().get(CSRF_URL)
    assert res.status_code == 200
    cookie = res.cookies["csrftoken"]
    assert cookie.value
    assert not cookie["httponly"]
    assert res.data["csrf_token"]


# --- change password -------------------------------------------------------------------------------


def test_change_password_clears_flag_and_kills_old_sessions(make_user):
    user = make_user(must_change_password=True)
    client, login_res = _logged_in_csrf_client(user)
    old_refresh = login_res.cookies["refresh"].value
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {login_res.data['access']}")

    res = client.post(
        CHANGE_PW_URL,
        {"current_password": DEFAULT_PASSWORD, "new_password": "N3w-Secure#Pass"},
        format="json",
    )

    assert res.status_code == 200
    assert res.data["user"]["must_change_password"] is False
    assert res.data["access"]
    user.refresh_from_db()
    assert user.must_change_password is False
    assert user.check_password("N3w-Secure#Pass")

    # The pre-change refresh token is dead; the new cookie works.
    new_refresh = res.cookies["refresh"].value
    client.cookies["refresh"] = old_refresh
    assert client.post(REFRESH_URL, **csrf_headers(client)).status_code == 401
    client.cookies["refresh"] = new_refresh
    assert client.post(REFRESH_URL, **csrf_headers(client)).status_code == 200

    entry = AuditLog.objects.get(action="auth.password_changed")
    assert entry.changes == {"must_change_password": [True, False]}
    assert "N3w-Secure#Pass" not in json.dumps(entry.changes)


def test_change_password_wrong_current_password(auth_client):
    client, _ = auth_client()
    res = client.post(
        CHANGE_PW_URL,
        {"current_password": "not-it", "new_password": "N3w-Secure#Pass"},
        format="json",
    )
    assert res.status_code == 400
    assert res.data["error"]["code"] == "validation_error"
    assert "current_password" in res.data["error"]["fields"]


def test_change_password_runs_django_validators(auth_client):
    client, _ = auth_client()
    res = client.post(
        CHANGE_PW_URL,
        {"current_password": DEFAULT_PASSWORD, "new_password": "123"},
        format="json",
    )
    assert res.status_code == 400
    assert res.data["error"]["fields"]["new_password"]


def test_change_password_requires_authentication(db):
    res = APIClient().post(
        CHANGE_PW_URL, {"current_password": "a", "new_password": "b"}, format="json"
    )
    assert res.status_code == 401
