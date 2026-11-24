"""/me per role and the must_change_password gate (BR-34)."""

import pytest
from django.urls import URLPattern, URLResolver, get_resolver
from rest_framework.permissions import AllowAny
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.core.permissions import PasswordChangeNotRequired

pytestmark = pytest.mark.django_db

ME_URL = "/api/v1/me/"
AUDIT_URL = "/api/v1/audit-logs/"


@pytest.mark.parametrize("role", Role.values)
def test_me_returns_current_user_for_every_role(auth_client, role):
    client, user = auth_client(role)
    res = client.get(ME_URL)
    assert res.status_code == 200
    assert res.data == {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": role,
        "must_change_password": False,
        "company": {"id": user.company.id, "name": user.company.name, "slug": user.company.slug},
        "employee_id": None,  # S2: a user without an Employee record
    }


def test_me_requires_authentication(db):
    res = APIClient().get(ME_URL)
    assert res.status_code == 401
    assert res.data["error"]["code"] == "not_authenticated"


def test_me_rejects_garbage_token(db):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION="Bearer garbage")
    res = client.get(ME_URL)
    assert res.status_code == 401
    assert res.data["error"]["code"] == "token_not_valid"


def test_password_change_required_gate(auth_client):
    client, user = auth_client(Role.HR_ADMIN, must_change_password=True)

    # Allowed while the flag is set
    me = client.get(ME_URL)
    assert me.status_code == 200
    assert me.data["must_change_password"] is True

    # Everything else is blocked
    res = client.get(AUDIT_URL)
    assert res.status_code == 403
    assert res.data["error"] == {
        "code": "password_change_required",
        "message": "You must change your password before continuing.",
        "fields": {},
    }

    # After changing the password the gate opens
    res = client.post(
        "/api/v1/auth/change-password/",
        {"current_password": "Str0ng!Passw0rd", "new_password": "N3w-Secure#Pass"},
        format="json",
    )
    assert res.status_code == 200
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['access']}")
    assert client.get(AUDIT_URL).status_code == 200


def _iter_views(patterns, prefix=""):
    for p in patterns:
        if isinstance(p, URLResolver):
            yield from _iter_views(p.url_patterns, prefix + str(p.pattern))
        elif isinstance(p, URLPattern):
            cls = getattr(p.callback, "cls", None)
            if cls is not None:
                yield prefix + str(p.pattern), cls


def test_every_protected_api_view_keeps_the_password_gate():
    """Guard rail: a view that overrides permission_classes must still include the gate
    (use HasRole/IsHRAdmin or PasswordChangeNotRequired), unless it is public (AllowAny)."""
    missing = []
    for route, cls in _iter_views(get_resolver().url_patterns):
        perms = list(cls.permission_classes)
        if AllowAny in perms:
            continue
        if not any(issubclass(p, PasswordChangeNotRequired) for p in perms):
            missing.append(route)
    assert missing == []
