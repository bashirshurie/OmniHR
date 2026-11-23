from django.db import models

from apps.core.models import TimeStampedModel


class Company(TimeStampedModel):
    """The tenant (BR-37, D-14). Every business record belongs to exactly one Company.

    `is_active` is stored but not enforced yet (SPEC Known limitations)."""

    name = models.CharField(max_length=150)
    slug = models.SlugField(max_length=50, unique=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "companies"

    def __str__(self):
        return self.name
