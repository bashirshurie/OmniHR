"""Recruitment business logic (F01, F02; BR-01…BR-06, BR-13). Views and serializers stay thin."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Count, Q, QuerySet
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.audit.services import log_action
from apps.core.exceptions import BusinessRuleError
from apps.core.transitions import transition

from .models import (
    APPLICATION_TRANSITIONS,
    JOB_TRANSITIONS,
    Application,
    ApplicationSource,
    ApplicationStatus,
    Candidate,
    Job,
    JobStatus,
)

PDF_MAGIC = b"%PDF-"
JOB_EDITABLE_FIELDS = (
    "title",
    "description",
    "department",
    "headcount",
    "salary_min",
    "salary_max",
    "closes_on",
)
# Moves allowed through POST applications/{id}/transition/. interview/offered/hired are reached
# through the interview and offer services (S1-a2).
MANUAL_APPLICATION_MOVES = (
    ApplicationStatus.SCREENING,
    ApplicationStatus.REJECTED,
    ApplicationStatus.WITHDRAWN,
)


def business_today() -> date:
    """Today in Africa/Nairobi (TIME_ZONE), the calendar every business date uses (A-02)."""
    return timezone.localdate()


def _jsonable(value):
    if isinstance(value, (Decimal, date)):
        return str(value)
    if hasattr(value, "pk"):
        return value.pk
    return value


# --- jobs (F01) --------------------------------------------------------------------------------------


def job_field_errors(*, headcount, salary_min, salary_max, closes_on) -> dict:
    """BR-03 as field errors: headcount ≥ 1; salary_min ≤ salary_max; closes_on today or later."""
    errors: dict[str, list[str]] = {}
    if headcount is not None and headcount < 1:
        errors["headcount"] = ["Headcount must be at least 1."]
    if salary_min is not None and salary_min < 0:
        errors["salary_min"] = ["Salary cannot be negative."]
    if salary_min is not None and salary_max is not None and salary_min > salary_max:
        errors["salary_max"] = ["Maximum salary must be greater than or equal to the minimum."]
    if closes_on is not None and closes_on < business_today():
        errors["closes_on"] = ["Closing date must be today or later."]
    return errors


def _check_job_fields(job: Job) -> None:
    errors = job_field_errors(
        headcount=job.headcount,
        salary_min=job.salary_min,
        salary_max=job.salary_max,
        closes_on=job.closes_on,
    )
    if errors:
        raise ValidationError(errors)


def _ensure_editable(job: Job) -> None:
    if job.status != JobStatus.DRAFT:
        raise BusinessRuleError(
            "job_not_editable", f"Only draft jobs can be changed; this job is '{job.status}'."
        )


@transaction.atomic
def create_job(*, company, actor, data: dict, ip=None) -> Job:
    """HM creates a draft job; they are its hiring manager (never taken from the request)."""
    job = Job.objects.create(
        company=company, hiring_manager=actor, status=JobStatus.DRAFT, **data
    )
    log_action(
        actor=actor,
        action="job.created",
        entity="Job",
        entity_id=job.pk,
        changes={k: _jsonable(v) for k, v in data.items()},
        ip=ip,
        company_id=company.pk,
    )
    return job


@transaction.atomic
def update_job(*, job: Job, actor, data: dict, ip=None) -> Job:
    locked = Job.objects.select_for_update().get(pk=job.pk)
    _ensure_editable(locked)
    changes = {}
    for field, value in data.items():
        if field not in JOB_EDITABLE_FIELDS:
            continue
        old = getattr(locked, field)
        if old != value:
            changes[field] = [_jsonable(old), _jsonable(value)]
            setattr(locked, field, value)
    if changes:
        locked.save()
        log_action(
            actor=actor, action="job.updated", entity="Job", entity_id=locked.pk, changes=changes, ip=ip
        )
    return locked


@transaction.atomic
def delete_job(*, job: Job, actor, ip=None) -> None:
    locked = Job.objects.select_for_update().get(pk=job.pk)
    _ensure_editable(locked)
    pk = locked.pk
    locked.delete()
    log_action(
        actor=actor,
        action="job.deleted",
        entity="Job",
        entity_id=pk,
        changes={"title": locked.title},
        ip=ip,
        company_id=locked.company_id,
    )


def _move_job(job: Job, to: str, actor, ip=None, *, set_fields: dict | None = None, **kw) -> Job:
    """transition() + extra fields saved in the same transaction; `job` is updated in place."""
    with transaction.atomic():
        locked = transition(job, to, actor, JOB_TRANSITIONS, ip=ip, **kw)
        if set_fields:
            for name, value in set_fields.items():
                setattr(locked, name, value)
                setattr(job, name, value)
            locked.save(update_fields=[*set_fields, "updated_at"])
    return job


def submit_job(*, job: Job, actor, ip=None) -> Job:
    """Owner HM: draft → pending_approval. BR-03 is checked again (closes_on may have passed)."""
    _check_job_fields(job)
    return _move_job(job, JobStatus.PENDING_APPROVAL, actor, ip, action="job.submitted")


def approve_job(*, job: Job, actor, ip=None) -> Job:
    """HR: pending_approval → open (BR-02). A job whose closing date has passed cannot open."""
    _check_job_fields(job)
    return _move_job(
        job,
        JobStatus.OPEN,
        actor,
        ip,
        action="job.approved",
        set_fields={"approved_at": timezone.now(), "approved_by": actor},
    )


def reject_job(*, job: Job, actor, reason: str, ip=None) -> Job:
    """HR: pending_approval → rejected; a reason is required (BR-02)."""
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError({"reason": ["A reason is required to reject a job."]})
    return _move_job(
        job,
        JobStatus.REJECTED,
        actor,
        ip,
        action="job.rejected",
        extra_changes={"reason": reason},
        set_fields={"reject_reason": reason},
    )


def revise_job(*, job: Job, actor, ip=None) -> Job:
    """Owner HM: rejected → draft, so the job can be edited and submitted again.
    reject_reason is kept so the HM can see what to fix."""
    return _move_job(job, JobStatus.DRAFT, actor, ip, action="job.revised")


def close_job(*, job: Job, actor, ip=None) -> Job:
    """HR: open → closed."""
    return _move_job(job, JobStatus.CLOSED, actor, ip, action="job.closed")


def close_job_if_filled(job: Job, actor=None, ip=None) -> bool:
    """BR-13: when hired applications reach headcount, an open job closes automatically.
    Called by S1-a2 after an offer is accepted (inside that transaction). Returns True if closed."""
    with transaction.atomic():
        locked = Job.objects.select_for_update().get(pk=job.pk)
        if locked.status != JobStatus.OPEN:
            return False
        hired = locked.applications.filter(status=ApplicationStatus.HIRED).count()
        if hired < locked.headcount:
            return False
        transition(
            locked,
            JobStatus.CLOSED,
            actor,
            JOB_TRANSITIONS,
            ip=ip,
            action="job.closed",
            extra_changes={"reason": "filled", "hired": hired, "headcount": locked.headcount},
        )
    job.status = JobStatus.CLOSED
    return True


def with_pipeline(queryset: QuerySet) -> QuerySet:
    """Annotate applications_count and one count per application status (one query)."""
    counts = {
        f"pipeline_{status}": Count("applications", filter=Q(applications__status=status))
        for status in ApplicationStatus.values
    }
    return queryset.annotate(applications_count=Count("applications"), **counts)


def pipeline_of(job: Job) -> dict[str, int]:
    if hasattr(job, "applications_count"):
        return {s: getattr(job, f"pipeline_{s}") for s in ApplicationStatus.values}
    counts = dict(
        job.applications.values_list("status").annotate(n=Count("id")).values_list("status", "n")
    )
    return {s: counts.get(s, 0) for s in ApplicationStatus.values}


# --- public careers + applications (F02) -------------------------------------------------------------


def public_open_jobs(company) -> QuerySet:
    """BR-01: only open jobs whose closing date (Nairobi) is today or later."""
    return Job.objects.filter(
        company=company, status=JobStatus.OPEN, closes_on__gte=business_today()
    ).select_related("department")


def validate_cv(cv) -> None:
    """BR-06: real PDF (magic bytes, not the extension or Content-Type) and ≤ 5 MB."""
    if cv is None:
        raise ValidationError({"cv": ["A CV (PDF) is required."]})
    if cv.size > settings.CV_MAX_BYTES:
        raise BusinessRuleError(
            "invalid_file",
            "The CV must be at most 5 MB.",
            fields={"cv": ["File is larger than 5 MB."]},
            status=400,
        )
    cv.seek(0)
    head = cv.read(len(PDF_MAGIC))
    cv.seek(0)
    if head != PDF_MAGIC:
        raise BusinessRuleError(
            "invalid_file",
            "The CV must be a PDF file.",
            fields={"cv": ["Only PDF files are accepted."]},
            status=400,
        )


@dataclass(frozen=True)
class ApplicantData:
    job_id: int
    full_name: str
    email: str
    phone: str = ""
    cover_letter: str = ""


def _get_or_create_candidate(company, data: ApplicantData) -> Candidate:
    """BR-04: an existing candidate (same company, same email in any case) is reused."""
    email = data.email.strip().lower()
    existing = Candidate.objects.filter(company=company, email__iexact=email).first()
    if existing:
        return existing
    try:
        with transaction.atomic():
            return Candidate.objects.create(
                company=company, full_name=data.full_name, email=email, phone=data.phone
            )
    except IntegrityError:  # created concurrently by another request
        return Candidate.objects.get(company=company, email__iexact=email)


def _duplicate():
    return BusinessRuleError(
        "duplicate_application", "You have already applied for this job with this email."
    )


def apply_to_job(*, company, data: ApplicantData, cv, ip=None) -> Application:
    """Public application (F02). Order of checks: job of this company (400) → job open (409
    job_not_open, BR-01/BR-05) → CV (400 invalid_file, BR-06) → duplicate (409, BR-04)."""
    job = Job.objects.filter(company=company, pk=data.job_id).first()
    if job is None:
        raise ValidationError({"job": ["This job does not exist."]})
    if job.status != JobStatus.OPEN or job.closes_on < business_today():
        raise BusinessRuleError("job_not_open", "This job is not accepting applications.")
    validate_cv(cv)

    stored_name = None
    try:
        with transaction.atomic():
            candidate = _get_or_create_candidate(company, data)
            if Application.objects.filter(company=company, job=job, candidate=candidate).exists():
                raise _duplicate()
            application = Application(
                company=company,
                job=job,
                candidate=candidate,
                status=ApplicationStatus.APPLIED,
                source=ApplicationSource.CAREERS,
                cover_letter=data.cover_letter,
            )
            application.cv_file.save("cv.pdf", cv, save=False)  # name is replaced by a UUID
            stored_name = application.cv_file.name
            try:
                with transaction.atomic():
                    application.save()
            except IntegrityError as exc:  # concurrent duplicate
                raise _duplicate() from exc
            log_action(
                actor=None,
                action="application.created",
                entity="Application",
                entity_id=application.pk,
                changes={"job": job.pk, "candidate": candidate.pk, "source": application.source},
                ip=ip,
                company_id=company.pk,
            )
    except Exception:
        if stored_name:
            Application._meta.get_field("cv_file").storage.delete(stored_name)
        raise
    return application


def move_application(*, application: Application, to: str, actor, reason: str = "", ip=None):
    """HR / owner HM: applied → screening, or (any open stage) → rejected / withdrawn.
    Rejecting requires a reason."""
    if to not in MANUAL_APPLICATION_MOVES:
        raise ValidationError({"to": [f"Allowed values: {', '.join(MANUAL_APPLICATION_MOVES)}."]})
    reason = (reason or "").strip()
    if to == ApplicationStatus.REJECTED and not reason:
        raise ValidationError({"reason": ["A reason is required to reject an application."]})

    with transaction.atomic():
        locked = transition(
            application,
            to,
            actor,
            APPLICATION_TRANSITIONS,
            ip=ip,
            extra_changes={"reason": reason} if reason else None,
        )
        if to == ApplicationStatus.REJECTED:
            locked.rejected_reason = reason
            locked.save(update_fields=["rejected_reason", "updated_at"])
            application.rejected_reason = reason
    return application
