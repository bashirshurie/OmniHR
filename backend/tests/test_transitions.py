"""core.transitions.transition() — T-37 (transition → AuditLog entry, no password)."""

import json

import pytest

from apps.audit.models import AuditLog
from apps.core.exceptions import BusinessRuleError
from apps.core.transitions import transition
from tests.testapp.models import WIDGET_TRANSITIONS, Widget

pytestmark = pytest.mark.django_db


def test_T37_transition_saves_and_writes_audit_entry(make_user):
    actor = make_user()
    widget = Widget.objects.create(name="w")

    result = transition(
        widget,
        "pending",
        actor,
        WIDGET_TRANSITIONS,
        ip="198.51.100.1",
        extra_changes={"note": "ready", "password": "hunter2"},
    )

    assert result.status == widget.status == "pending"
    assert Widget.objects.get(pk=widget.pk).status == "pending"

    entry = AuditLog.objects.get(entity="Widget")
    assert entry.actor == actor
    assert entry.action == "widget.pending"
    assert entry.entity_id == str(widget.pk)
    assert entry.changes == {"status": ["draft", "pending"], "note": "ready"}
    assert entry.ip == "198.51.100.1"
    assert "hunter2" not in json.dumps(entry.changes)


def test_invalid_transition_is_409_and_changes_nothing(make_user):
    widget = Widget.objects.create(name="w")

    with pytest.raises(BusinessRuleError) as exc:
        transition(widget, "approved", make_user(), WIDGET_TRANSITIONS)

    assert exc.value.status_code == 409
    assert exc.value.code == "invalid_transition"
    assert Widget.objects.get(pk=widget.pk).status == "draft"
    assert not AuditLog.objects.filter(entity="Widget").exists()


def test_transition_uses_current_db_state_not_stale_object(make_user):
    """A stale in-memory object cannot sneak past the map: the row is re-read FOR UPDATE."""
    actor = make_user()
    widget = Widget.objects.create(name="w")
    stale = Widget.objects.get(pk=widget.pk)
    transition(widget, "pending", actor, WIDGET_TRANSITIONS)
    transition(widget, "approved", actor, WIDGET_TRANSITIONS)

    with pytest.raises(BusinessRuleError):
        transition(stale, "pending", actor, WIDGET_TRANSITIONS)  # stale says 'draft'


def test_audit_failure_rolls_back_the_status_change(make_user, monkeypatch):
    widget = Widget.objects.create(name="w")

    def boom(**kwargs):
        raise RuntimeError("audit down")

    monkeypatch.setattr("apps.core.transitions.log_action", boom)
    with pytest.raises(RuntimeError):
        transition(widget, "pending", make_user(), WIDGET_TRANSITIONS)
    assert Widget.objects.get(pk=widget.pk).status == "draft"
