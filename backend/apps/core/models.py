from django.db import models


class TimeStampedModel(models.Model):
    """Base for every model: created_at / updated_at (stored in UTC)."""

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class TenantModel(TimeStampedModel):
    """Base for every business model from S1 onward (BR-37, D-14).

    `company` is set by the server (TenantScopedViewSetMixin.perform_create), never from the
    request body. Uniqueness that is per organisation must include `company`, e.g.
    `UniqueConstraint(fields=["company", "employee_no"], name="...")`.
    """

    company = models.ForeignKey(
        "organization.Company",
        on_delete=models.PROTECT,
        related_name="+",
        db_index=True,
    )

    class Meta:
        abstract = True
