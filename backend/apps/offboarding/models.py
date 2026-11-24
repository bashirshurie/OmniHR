"""Offboarding (F12; BR-32, D-48…D-52). Records are never deleted (D-27)."""

from django.conf import settings
from django.db import models

from apps.core.models import TenantModel


class OffboardingStatus(models.TextChoices):
    INITIATED = "initiated", "Initiated"
    COMPLETED = "completed", "Completed"
    CANCELLED = "cancelled", "Cancelled"


# SPEC §5 + D-48: initiated → completed / cancelled · cancelled → initiated (re-initiate).
OFFBOARDING_TRANSITIONS = {
    OffboardingStatus.INITIATED: (OffboardingStatus.COMPLETED, OffboardingStatus.CANCELLED),
    OffboardingStatus.CANCELLED: (OffboardingStatus.INITIATED,),
}

# An offboarding that sets the end of employment (D-52).
ENDING_STATUSES = (OffboardingStatus.INITIATED, OffboardingStatus.COMPLETED)


class OffboardingReason(models.TextChoices):
    RESIGNATION = "resignation", "Resignation"
    TERMINATION = "termination", "Termination"
    CONTRACT_END = "contract_end", "Contract end"
    OTHER = "other", "Other"


# Checklist template (D-48): (key, title, a manager of the employee may tick it).
CHECKLIST_TEMPLATE = (
    ("equipment", "Return company equipment", True),
    ("access", "Revoke system access", False),
    ("handover", "Knowledge handover", True),
    ("exit_interview", "Exit interview", False),
    ("final_settlement", "Final settlement sent to payroll", False),
)
CHECKLIST_KEYS = tuple(key for key, _, _ in CHECKLIST_TEMPLATE)
MANAGER_ITEMS = frozenset(key for key, _, manager in CHECKLIST_TEMPLATE if manager)


def new_checklist() -> list[dict]:
    return [
        {"key": key, "title": title, "done": False, "done_by": None, "done_by_name": None, "done_at": None}
        for key, title, _ in CHECKLIST_TEMPLATE
    ]


class Offboarding(TenantModel):
    """One per employee (1:1). `checklist` is a list of the template items, each with
    done / done_by (user id) / done_by_name / done_at (ISO UTC)."""

    employee = models.OneToOneField("employees.Employee", on_delete=models.PROTECT, related_name="offboarding")
    last_day = models.DateField()
    reason = models.CharField(max_length=20, choices=OffboardingReason.choices)
    notes = models.TextField(blank=True, default="")
    checklist = models.JSONField(default=new_checklist)
    status = models.CharField(max_length=10, choices=OffboardingStatus.choices, default=OffboardingStatus.INITIATED)
    initiated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    completed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["last_day", "id"]
        indexes = [models.Index(fields=["status"], name="offboarding_status_idx")]

    def __str__(self):
        return f"{self.employee_id} → {self.last_day} ({self.status})"

    @property
    def open_items(self) -> list[str]:
        return [item["key"] for item in self.checklist if not item.get("done")]
