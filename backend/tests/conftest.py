import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.accounts.models import Role

from .factories import DEFAULT_PASSWORD, UserFactory

LOGIN_URL = "/api/v1/auth/login/"
CSRF_URL = "/api/v1/auth/csrf/"


@pytest.fixture(autouse=True)
def _clear_cache():
    """Throttle counters live in the cache; every test starts fresh."""
    cache.clear()
    yield
    cache.clear()


@pytest.fixture(autouse=True)
def _private_media(settings, tmp_path):
    """Uploaded files (CVs) go to a per-test temporary MEDIA_ROOT."""
    settings.MEDIA_ROOT = tmp_path / "media"


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def csrf_client():
    """A client that enforces CSRF like a real browser would."""
    return APIClient(enforce_csrf_checks=True)


@pytest.fixture
def make_user(db):
    def _make(role=Role.EMPLOYEE, **kwargs):
        return UserFactory(role=role, **kwargs)

    return _make


@pytest.fixture
def auth_client(make_user):
    """auth_client(role) → (client with Bearer access token, user)."""

    def _auth(role=Role.EMPLOYEE, **kwargs):
        user = make_user(role=role, **kwargs)
        client = APIClient()
        res = client.post(LOGIN_URL, {"email": user.email, "password": DEFAULT_PASSWORD}, format="json")
        assert res.status_code == 200, res.content
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['access']}")
        return client, user

    return _auth


def login(client, user, password=DEFAULT_PASSWORD, **extra):
    return client.post(LOGIN_URL, {"email": user.email, "password": password}, format="json", **extra)


def csrf_headers(client) -> dict:
    """X-CSRFToken header taken from the csrftoken cookie (double submit)."""
    if "csrftoken" not in client.cookies:
        client.get(CSRF_URL)
    return {"HTTP_X_CSRFTOKEN": client.cookies["csrftoken"].value}
