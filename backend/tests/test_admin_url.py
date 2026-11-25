"""D-56: the Django admin lives at settings.DJANGO_ADMIN_URL, never at /admin/ (an SPA prefix)."""

import pytest
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.urls import reverse

from config.settings.base import validate_admin_url


def test_admin_served_at_configured_url(client):
    admin_root = "/" + settings.DJANGO_ADMIN_URL
    assert settings.DJANGO_ADMIN_URL != "admin/"
    assert reverse("admin:index") == admin_root

    response = client.get(admin_root + "login/")
    assert response.status_code == 200
    assert b"Django administration" in response.content


@pytest.mark.parametrize("path", ["/admin/", "/admin/login/", "/admin/employees", "/admin/offboarding/3"])
def test_admin_prefix_is_not_django(client, path):
    assert client.get(path).status_code == 404


@pytest.mark.parametrize("value", ["django-admin/", "ops-1a2b3c4d5e6f7a8b/", "Ops_2/"])
def test_validate_admin_url_accepts(value):
    assert validate_admin_url(value) == value


@pytest.mark.parametrize(
    "value",
    ["admin/", "Admin/", "api/", "static/", "assets/", "health/", "media/", "protected-media/",
     "ops", "/ops/", "ops/x/", "", "ops x/", "ops;/", "-ops/"],
)
def test_validate_admin_url_rejects(value):
    with pytest.raises(ImproperlyConfigured):
        validate_admin_url(value)
