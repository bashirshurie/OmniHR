"""X03 / BR-36: audit log is append-only and HR-only."""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.audit.models import AppendOnlyError, AuditLog
from apps.audit.services import log_action

pytestmark = pytest.mark.django_db

AUDIT_URL = "/api/v1/audit-logs/"


def test_hr_admin_can_list_audit_logs(auth_client):
    client, user = auth_client(Role.HR_ADMIN)  # the login itself is audited
    res = client.get(AUDIT_URL)
    assert res.status_code == 200
    assert set(res.data) == {"count", "next", "previous", "results"}
    assert res.data["count"] >= 1
    row = res.data["results"][0]
    assert row["action"] == "auth.login"
    assert row["actor"] == user.id
    assert row["actor_email"] == user.email


@pytest.mark.parametrize("role", [Role.HIRING_MANAGER, Role.EMPLOYEE, Role.PAYROLL_OFFICER])
def test_other_roles_get_403(auth_client, role):
    client, _ = auth_client(role)
    for url in (AUDIT_URL, f"{AUDIT_URL}1/"):
        res = client.get(url)
        assert res.status_code == 403
        assert res.data["error"]["code"] == "forbidden"


def test_anonymous_gets_401(db):
    assert APIClient().get(AUDIT_URL).status_code == 401


def test_audit_log_api_is_read_only(auth_client):
    client, _ = auth_client(Role.HR_ADMIN)
    entry = AuditLog.objects.first()
    assert client.post(AUDIT_URL, {"action": "x"}, format="json").status_code == 405
    assert client.delete(f"{AUDIT_URL}{entry.id}/").status_code == 405
    assert client.patch(f"{AUDIT_URL}{entry.id}/", {"action": "x"}, format="json").status_code == 405


def test_filters_by_entity_actor_action_and_date(auth_client, make_user):
    client, hr = auth_client(Role.HR_ADMIN)
    other = make_user()
    log_action(actor=other, action="widget.pending", entity="Widget", entity_id=7)
    log_action(actor=hr, action="job.approve", entity="Job", entity_id=3)

    res = client.get(AUDIT_URL, {"entity": "widget"})
    assert [r["entity_id"] for r in res.data["results"]] == ["7"]

    res = client.get(AUDIT_URL, {"actor": other.id})
    assert [r["action"] for r in res.data["results"]] == ["widget.pending"]

    res = client.get(AUDIT_URL, {"action": "job.approve"})
    assert res.data["count"] == 1

    today = timezone.localdate()
    assert client.get(AUDIT_URL, {"date_from": today, "date_to": today}).data["count"] == 3
    tomorrow = today + timedelta(days=1)
    assert client.get(AUDIT_URL, {"date_from": tomorrow}).data["count"] == 0

    bad = client.get(AUDIT_URL, {"date_from": "not-a-date"})
    assert bad.status_code == 400
    assert bad.data["error"]["code"] == "validation_error"
    assert "date_from" in bad.data["error"]["fields"]


def test_page_size_is_capped_at_100(auth_client):
    client, hr = auth_client(Role.HR_ADMIN)
    AuditLog.objects.bulk_create(
        [
            AuditLog(company=hr.company, action="bulk", entity="Widget", entity_id=str(i))
            for i in range(105)
        ]
    )
    res = client.get(AUDIT_URL, {"page_size": 500})
    assert res.data["count"] == 106
    assert len(res.data["results"]) == 100
    assert res.data["next"]


def test_audit_log_is_append_only(make_user):
    entry = log_action(actor=make_user(), action="x", entity="Widget", entity_id=1)

    entry.action = "tampered"
    with pytest.raises(AppendOnlyError):
        entry.save()
    with pytest.raises(AppendOnlyError):
        entry.delete()
    with pytest.raises(AppendOnlyError):
        AuditLog.objects.filter(pk=entry.pk).update(action="tampered")
    with pytest.raises(AppendOnlyError):
        AuditLog.objects.all().delete()

    entry.refresh_from_db()
    assert entry.action == "x"


def test_log_action_never_stores_secrets(db):
    entry = log_action(
        actor=None,
        action="x",
        entity="Widget",
        changes={
            "name": ["a", "b"],
            "password": "p1",
            "new_password": "p2",
            "access": "jwt",
            "refresh": "jwt",
            "api_token": "t",
            "nested": {"Password": "p3", "ok": 1, "items": [{"secret_key": "s", "v": 2}]},
            "file_content": "binary",
            "must_change_password": [True, False],  # a flag, not a secret: kept
        },
    )
    assert entry.changes == {
        "name": ["a", "b"],
        "nested": {"ok": 1, "items": [{"v": 2}]},
        "must_change_password": [True, False],
    }
