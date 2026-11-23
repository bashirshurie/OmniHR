"""Test-only models (installed only in config.settings.test): Widget for transition(),
Folder/Note for tenancy."""

from django.conf import settings
from django.db import models

from apps.core.models import TenantModel, TimeStampedModel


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


class Folder(TenantModel):
    """Tenant-owned record used by the tenancy tests (BR-37)."""

    name = models.CharField(max_length=50)

    class Meta:
        app_label = "testapp"
        ordering = ["id"]
        constraints = [
            # the per-company uniqueness pattern every S1+ model follows
            models.UniqueConstraint(fields=["company", "name"], name="testapp_folder_company_name_uq"),
        ]


class Note(TenantModel):
    """Has two client-supplied FKs: one to a tenant model, one to User (like Job.hiring_manager)."""

    title = models.CharField(max_length=50)
    folder = models.ForeignKey(Folder, on_delete=models.PROTECT, related_name="notes")
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )

    class Meta:
        app_label = "testapp"
        ordering = ["id"]
