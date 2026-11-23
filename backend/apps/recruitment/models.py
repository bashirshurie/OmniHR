"""Recruitment (F01, F02): Job, Candidate, Application. All tenant-owned (BR-37)."""

import uuid

from django.conf import settings
from django.db import models
from django.db.models.functions import Lower

from apps.core.models import TenantModel


class JobStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    PENDING_APPROVAL = "pending_approval", "Pending approval"
    OPEN = "open", "Open"
    CLOSED = "closed", "Closed"
    REJECTED = "rejected", "Rejected"


# SPEC §5: draft → pending_approval → open → closed · pending_approval → rejected → draft (revise)
JOB_TRANSITIONS = {
    JobStatus.DRAFT: {JobStatus.PENDING_APPROVAL},
    JobStatus.PENDING_APPROVAL: {JobStatus.OPEN, JobStatus.REJECTED},
    JobStatus.OPEN: {JobStatus.CLOSED},
    JobStatus.REJECTED: {JobStatus.DRAFT},
    JobStatus.CLOSED: set(),
}


class ApplicationStatus(models.TextChoices):
    APPLIED = "applied", "Applied"
    SCREENING = "screening", "Screening"
    INTERVIEW = "interview", "Interview"
    OFFERED = "offered", "Offered"
    HIRED = "hired", "Hired"
    REJECTED = "rejected", "Rejected"
    WITHDRAWN = "withdrawn", "Withdrawn"


_EXIT = {ApplicationStatus.REJECTED, ApplicationStatus.WITHDRAWN}

# SPEC §5: applied → screening → interview → offered → hired · (any open stage) → rejected / withdrawn
APPLICATION_TRANSITIONS = {
    ApplicationStatus.APPLIED: {ApplicationStatus.SCREENING, *_EXIT},
    ApplicationStatus.SCREENING: {ApplicationStatus.INTERVIEW, *_EXIT},
    ApplicationStatus.INTERVIEW: {ApplicationStatus.OFFERED, *_EXIT},
    ApplicationStatus.OFFERED: {ApplicationStatus.HIRED, *_EXIT},
    ApplicationStatus.HIRED: set(),
    ApplicationStatus.REJECTED: set(),
    ApplicationStatus.WITHDRAWN: set(),
}


class ApplicationSource(models.TextChoices):
    CAREERS = "careers", "Careers page"
    REFERRAL = "referral", "Referral"
    OTHER = "other", "Other"


class Job(TenantModel):
    title = models.CharField(max_length=150)
    description = models.TextField()
    department = models.ForeignKey(
        "organization.Department", on_delete=models.PROTECT, related_name="jobs"
    )
    hiring_manager = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="managed_jobs"
    )
    headcount = models.PositiveIntegerField(default=1)
    salary_min = models.DecimalField(max_digits=12, decimal_places=2)
    salary_max = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=20, choices=JobStatus.choices, default=JobStatus.DRAFT)
    # Business date (Africa/Nairobi): open on Careers while today <= closes_on (BR-01, BR-03).
    closes_on = models.DateField()
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="approved_jobs",
    )
    reject_reason = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(salary_min__lte=models.F("salary_max")),
                name="job_salary_min_lte_max",
            ),
            models.CheckConstraint(condition=models.Q(headcount__gte=1), name="job_headcount_gte_1"),
            models.CheckConstraint(condition=models.Q(salary_min__gte=0), name="job_salary_min_gte_0"),
        ]
        indexes = [models.Index(fields=["company", "status"], name="job_company_status_idx")]

    def __str__(self):
        return self.title


class Candidate(TenantModel):
    """A person who applied to this company (A-06: no user account). Each company owns its
    candidates; identified by email, case-insensitive (BR-04)."""

    full_name = models.CharField(max_length=150)
    email = models.EmailField(max_length=254)
    phone = models.CharField(max_length=30, blank=True, default="")

    class Meta:
        ordering = ["full_name"]
        constraints = [
            models.UniqueConstraint(
                "company", Lower("email"), name="candidate_company_email_lower_uq"
            ),
        ]

    def __str__(self):
        return f"{self.full_name} <{self.email}>"

    def save(self, *args, **kwargs):
        self.email = (self.email or "").strip().lower()
        super().save(*args, **kwargs)


def cv_upload_to(instance, filename):
    """BR-06: random name, never the client's filename. Stored under the private MEDIA_ROOT."""
    return f"cvs/{uuid.uuid4().hex}.pdf"


class Application(TenantModel):
    job = models.ForeignKey(Job, on_delete=models.PROTECT, related_name="applications")
    candidate = models.ForeignKey(Candidate, on_delete=models.PROTECT, related_name="applications")
    status = models.CharField(
        max_length=20, choices=ApplicationStatus.choices, default=ApplicationStatus.APPLIED
    )
    source = models.CharField(
        max_length=20, choices=ApplicationSource.choices, default=ApplicationSource.CAREERS
    )
    cover_letter = models.TextField(blank=True, default="")
    # The CV sent with this application (each application keeps its own).
    cv_file = models.FileField(upload_to=cv_upload_to, max_length=200, blank=True)
    rejected_reason = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "job", "candidate"], name="application_company_job_candidate_uq"
            ),
        ]
        indexes = [models.Index(fields=["job", "status"], name="application_job_status_idx")]

    def __str__(self):
        return f"{self.candidate} → {self.job}"
