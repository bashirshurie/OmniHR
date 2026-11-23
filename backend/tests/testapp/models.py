"""Test-only model (installed only in config.settings.test) for exercising transition()."""

from django.db import models

from apps.core.models import TimeStampedModel


class Widget(TimeStampedModel):
    name = models.CharField(max_length=50)
    status = models.CharField(max_length=20, default="draft")
    secret_note = models.CharField(max_length=50, blank=True)

    class Meta:
        app_label = "testapp"


WIDGET_TRANSITIONS = {
    "draft": {"pending"},
    "pending": {"approved", "draft"},
    "approved": set(),
}
