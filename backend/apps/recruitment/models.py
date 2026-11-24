"""Recruitment (F01–F05): Job, Candidate, Application, CandidateScore, Interview, Offer.
All tenant-owned (BR-37)."""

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


# --- scoring, interviews, offers (F03–F05) -----------------------------------------------------------


class CandidateScore(TenantModel):
    """One score per scorer per application (BR-07); each criterion 1–5."""

    application = models.ForeignKey(Application, on_delete=models.PROTECT, related_name="scores")
    scorer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="candidate_scores"
    )
    skills = models.PositiveSmallIntegerField()
    experience = models.PositiveSmallIntegerField()
    culture = models.PositiveSmallIntegerField()
    comment = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["created_at", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "application", "scorer"], name="score_company_application_scorer_uq"
            ),
            *[
                models.CheckConstraint(
                    condition=models.Q(**{f"{c}__gte": 1, f"{c}__lte": 5}), name=f"score_{c}_1_5"
                )
                for c in ("skills", "experience", "culture")
            ],
        ]

    def __str__(self):
        return f"Score by {self.scorer_id} on application {self.application_id}"


class InterviewStatus(models.TextChoices):
    SCHEDULED = "scheduled", "Scheduled"
    COMPLETED = "completed", "Completed"
    CANCELLED = "cancelled", "Cancelled"
    NO_SHOW = "no_show", "No show"


# SPEC §5: scheduled → completed / cancelled / no_show
INTERVIEW_TRANSITIONS = {
    InterviewStatus.SCHEDULED: {
        InterviewStatus.COMPLETED,
        InterviewStatus.CANCELLED,
        InterviewStatus.NO_SHOW,
    },
    InterviewStatus.COMPLETED: set(),
    InterviewStatus.CANCELLED: set(),
    InterviewStatus.NO_SHOW: set(),
}


class InterviewMode(models.TextChoices):
    ONSITE = "onsite", "On site"
    VIDEO = "video", "Video call"
    PHONE = "phone", "Phone"


class Interview(TenantModel):
    application = models.ForeignKey(Application, on_delete=models.PROTECT, related_name="interviews")
    interviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="interviews"
    )
    scheduled_at = models.DateTimeField()
    duration_min = models.PositiveIntegerField(default=60)
    mode = models.CharField(max_length=10, choices=InterviewMode.choices, default=InterviewMode.VIDEO)
    location = models.CharField(max_length=255, blank=True, default="")
    status = models.CharField(
        max_length=20, choices=InterviewStatus.choices, default=InterviewStatus.SCHEDULED
    )
    feedback = models.TextField(blank=True, default="")
    rating = models.PositiveSmallIntegerField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )

    class Meta:
        ordering = ["scheduled_at", "id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(duration_min__gte=1, duration_min__lte=480),
                name="interview_duration_1_480",
            ),
            models.CheckConstraint(
                condition=models.Q(rating__isnull=True) | models.Q(rating__gte=1, rating__lte=5),
                name="interview_rating_1_5",
            ),
        ]
        indexes = [
            models.Index(fields=["interviewer", "scheduled_at"], name="interview_interviewer_at_idx")
        ]

    def __str__(self):
        return f"Interview {self.pk} for application {self.application_id}"


class OfferStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    PENDING_APPROVAL = "pending_approval", "Pending approval"
    APPROVED = "approved", "Approved"
    SENT = "sent", "Sent"
    ACCEPTED = "accepted", "Accepted"
    DECLINED = "declined", "Declined"
    EXPIRED = "expired", "Expired"


# SPEC §5: draft → pending_approval → approved → sent → accepted / declined / expired
OFFER_TRANSITIONS = {
    OfferStatus.DRAFT: {OfferStatus.PENDING_APPROVAL},
    OfferStatus.PENDING_APPROVAL: {OfferStatus.APPROVED},
    OfferStatus.APPROVED: {OfferStatus.SENT},
    OfferStatus.SENT: {OfferStatus.ACCEPTED, OfferStatus.DECLINED, OfferStatus.EXPIRED},
    OfferStatus.ACCEPTED: set(),
    OfferStatus.DECLINED: set(),
    OfferStatus.EXPIRED: set(),
}


class Offer(TenantModel):
    """One offer per application (BR-09). Money: Decimal(12,2)."""

    application = models.OneToOneField(Application, on_delete=models.PROTECT, related_name="offer")
    salary = models.DecimalField(max_digits=12, decimal_places=2)
    start_date = models.DateField()
    status = models.CharField(max_length=20, choices=OfferStatus.choices, default=OfferStatus.DRAFT)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="approved_offers",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    responded_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(condition=models.Q(salary__gte=0), name="offer_salary_gte_0"),
        ]
        indexes = [models.Index(fields=["company", "status"], name="offer_company_status_idx")]

    def __str__(self):
        return f"Offer {self.pk} for application {self.application_id}"
