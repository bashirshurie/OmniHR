"""Performance reviews (F11; BR-31, D-49)."""

import re

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import TenantModel

RATING_FIELDS = ("quality", "delivery", "teamwork", "communication")
PERIOD_RE = re.compile(r"^(?P<year>\d{4})-H(?P<half>[12])$")


class ReviewStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    SUBMITTED = "submitted", "Submitted"
    ACKNOWLEDGED = "acknowledged", "Acknowledged"


# SPEC §5: draft → submitted → acknowledged.
REVIEW_TRANSITIONS = {
    ReviewStatus.DRAFT: (ReviewStatus.SUBMITTED,),
    ReviewStatus.SUBMITTED: (ReviewStatus.ACKNOWLEDGED,),
}


def _rating_field():
    return models.PositiveSmallIntegerField(null=True, blank=True)


def _rating_check(name: str) -> models.CheckConstraint:
    return models.CheckConstraint(
        condition=Q(**{f"{name}__isnull": True}) | Q(**{f"{name}__gte": 1, f"{name}__lte": 5}),
        name=f"review_{name}_1_5",
    )


class Review(TenantModel):
    """One review per employee per half-year period (BR-31). Ratings may be empty while draft;
    all four are required to submit. `overall` is computed by the server."""

    employee = models.ForeignKey("employees.Employee", on_delete=models.PROTECT, related_name="reviews")
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    period = models.CharField(max_length=7)
    quality = _rating_field()
    delivery = _rating_field()
    teamwork = _rating_field()
    communication = _rating_field()
    overall = models.DecimalField(max_digits=3, decimal_places=2, null=True, blank=True)
    goals = models.TextField(blank=True, default="")
    strengths = models.TextField(blank=True, default="")
    improvements = models.TextField(blank=True, default="")
    status = models.CharField(max_length=12, choices=ReviewStatus.choices, default=ReviewStatus.DRAFT)
    employee_comment = models.TextField(blank=True, default="")
    submitted_at = models.DateTimeField(null=True, blank=True)
    acknowledged_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-period", "employee_id"]
        constraints = [
            models.UniqueConstraint(fields=["company", "employee", "period"], name="review_company_employee_period_uq"),
            *(_rating_check(name) for name in RATING_FIELDS),
        ]
        indexes = [models.Index(fields=["status"], name="review_status_idx")]

    def __str__(self):
        return f"{self.employee_id} {self.period} ({self.status})"
