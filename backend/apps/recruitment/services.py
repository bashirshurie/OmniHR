"""Recruitment business logic (F01–F05; BR-01…BR-13). Views and serializers stay thin."""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Count, F, Q, QuerySet, Sum
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.accounts.models import Role, User
from apps.audit.services import log_action
from apps.core.exceptions import BusinessRuleError
from apps.core.transitions import transition
from apps.employees.models import Employee
from apps.employees.services import create_employee

from .models import (
    APPLICATION_TRANSITIONS,
    INTERVIEW_TRANSITIONS,
    JOB_TRANSITIONS,
    OFFER_TRANSITIONS,
    Application,
    ApplicationSource,
    ApplicationStatus,
    Candidate,
    CandidateScore,
    Interview,
    InterviewStatus,
    Job,
    JobStatus,
    Offer,
    OfferStatus,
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


def _move(obj, to: str, actor, allowed, ip=None, *, set_fields: dict | None = None, **kw):
    """transition() + extra fields saved in the same transaction; `obj` is updated in place."""
    with transaction.atomic():
        locked = transition(obj, to, actor, allowed, ip=ip, **kw)
        if set_fields:
            for name, value in set_fields.items():
                setattr(locked, name, value)
                setattr(obj, name, value)
            locked.save(update_fields=[*set_fields, "updated_at"])
    return obj


# --- candidate scoring (F03, BR-07) ------------------------------------------------------------------

ACTIVE_STAGES = (ApplicationStatus.SCREENING, ApplicationStatus.INTERVIEW)
SCORE_CRITERIA = ("skills", "experience", "culture")


def _invalid_stage(application: Application, what: str) -> BusinessRuleError:
    return BusinessRuleError(
        "invalid_stage",
        f"{what} is only possible while the application is in screening or interview; "
        f"it is '{application.status}'.",
    )


def upsert_score(
    *, application: Application, scorer, data: dict, ip=None
) -> tuple[CandidateScore, bool]:
    """BR-07: one score per scorer per application, only in screening/interview. A second
    submission by the same scorer updates their score. Returns (score, created)."""
    with transaction.atomic():
        # Locking the application serialises concurrent submissions by the same scorer.
        locked = Application.objects.select_for_update().get(pk=application.pk)
        if locked.status not in ACTIVE_STAGES:
            raise _invalid_stage(locked, "Scoring")
        values = {name: data[name] for name in (*SCORE_CRITERIA, "comment") if name in data}
        score, created = CandidateScore.objects.update_or_create(
            company_id=locked.company_id, application=locked, scorer=scorer, defaults=values
        )
        log_action(
            actor=scorer,
            action="score.created" if created else "score.updated",
            entity="CandidateScore",
            entity_id=score.pk,
            changes={"application": locked.pk, **{k: values[k] for k in SCORE_CRITERIA}},
            ip=ip,
            company_id=locked.company_id,
        )
    return score, created


def average_of(total, count) -> Decimal | None:
    """Mean of all criteria of all scorers, 2 decimals ROUND_HALF_UP; None without scores."""
    if not count:
        return None
    value = Decimal(total) / (Decimal(count) * len(SCORE_CRITERIA))
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def with_score_totals(queryset: QuerySet) -> QuerySet:
    """Annotate score_total / score_count so average_score needs no query per row."""
    return queryset.annotate(
        score_total=Sum(F("scores__skills") + F("scores__experience") + F("scores__culture")),
        score_count=Count("scores"),
    )


def average_score(application: Application) -> Decimal | None:
    if hasattr(application, "score_count"):
        return average_of(application.score_total, application.score_count)
    scores = list(application.scores.all())
    return average_of(sum(s.skills + s.experience + s.culture for s in scores), len(scores))


# --- interviews (F04, BR-08) -------------------------------------------------------------------------

INTERVIEWER_ROLES = (Role.HR_ADMIN, Role.HIRING_MANAGER)
DEFAULT_INTERVIEW_MINUTES = 60
MAX_INTERVIEW_MINUTES = 480  # matches the interview_duration_1_480 check constraint
INTERVIEW_EDITABLE_FIELDS = ("interviewer", "scheduled_at", "duration_min", "mode", "location")


def check_interviewer(interviewer, company_id) -> None:
    """D-18: an active HR Admin or Hiring Manager of the same company → else 400 field error."""
    if (
        interviewer.company_id != company_id
        or not interviewer.is_active
        or interviewer.role not in INTERVIEWER_ROLES
    ):
        raise ValidationError(
            {"interviewer": ["The interviewer must be an active HR Admin or Hiring Manager."]}
        )


def _check_future(scheduled_at) -> None:
    if scheduled_at <= timezone.now():
        raise ValidationError({"scheduled_at": ["The interview must be scheduled in the future."]})


def _check_no_overlap(interviewer, start, duration_min: int, exclude_pk=None) -> None:
    """BR-08: the interviewer has no other *scheduled* interview (D-19) overlapping
    [start, start + duration). Call with the interviewer's row locked."""
    end = start + timedelta(minutes=duration_min)
    nearby = Interview.objects.filter(
        interviewer=interviewer,
        status=InterviewStatus.SCHEDULED,
        scheduled_at__lt=end,
        scheduled_at__gt=start - timedelta(minutes=MAX_INTERVIEW_MINUTES),
    ).exclude(pk=exclude_pk)
    for other in nearby:
        if other.scheduled_at + timedelta(minutes=other.duration_min) > start:
            raise BusinessRuleError(
                "interviewer_conflict",
                "The interviewer already has an interview at that time.",
                fields={"scheduled_at": ["The interviewer is busy at this time."]},
            )


def _lock_interviewer(interviewer) -> None:
    """Serialise bookings per interviewer so two requests cannot both pass the overlap check."""
    User.objects.select_for_update().filter(pk=interviewer.pk).exists()


def schedule_interview(*, application: Application, actor, data: dict, ip=None) -> Interview:
    """BR-08: application in screening/interview, future time, interviewer of the same company
    (HR/HM, D-18) and free at that time. Moves a screening application to `interview`."""
    interviewer = data["interviewer"]
    duration = data.get("duration_min") or DEFAULT_INTERVIEW_MINUTES
    with transaction.atomic():
        locked_app = Application.objects.select_for_update().get(pk=application.pk)
        if locked_app.status not in ACTIVE_STAGES:
            raise _invalid_stage(locked_app, "Scheduling an interview")
        _check_future(data["scheduled_at"])
        check_interviewer(interviewer, locked_app.company_id)
        _lock_interviewer(interviewer)
        _check_no_overlap(interviewer, data["scheduled_at"], duration)

        interview = Interview(
            company_id=locked_app.company_id,
            application=locked_app,
            interviewer=interviewer,
            scheduled_at=data["scheduled_at"],
            duration_min=duration,
            location=data.get("location", ""),
            status=InterviewStatus.SCHEDULED,
            created_by=actor,
        )
        if data.get("mode"):
            interview.mode = data["mode"]
        interview.save()
        log_action(
            actor=actor,
            action="interview.scheduled",
            entity="Interview",
            entity_id=interview.pk,
            changes={
                "application": locked_app.pk,
                "interviewer": interviewer.pk,
                "scheduled_at": interview.scheduled_at.isoformat(),
                "duration_min": duration,
            },
            ip=ip,
            company_id=locked_app.company_id,
        )
        if locked_app.status == ApplicationStatus.SCREENING:
            transition(
                application,
                ApplicationStatus.INTERVIEW,
                actor,
                APPLICATION_TRANSITIONS,
                ip=ip,
                extra_changes={"interview": interview.pk},
            )
    return interview


def _ensure_scheduled(interview: Interview) -> None:
    """D-57: only a `scheduled` interview can be edited / rescheduled or deleted (409 otherwise)."""
    if interview.status != InterviewStatus.SCHEDULED:
        raise BusinessRuleError(
            "interview_not_editable",
            f"Only scheduled interviews can be changed; this one is '{interview.status}'.",
        )


def update_interview(*, interview: Interview, actor, data: dict, ip=None) -> Interview:
    """Reschedule / edit while `scheduled` (D-57): the same rules as scheduling — future time,
    active HR/HM interviewer of the company (D-18), no overlap (BR-08, D-19). The audit entry
    `interview.updated` holds {field: [old, new]} and feeds the application's
    `interview_history` timeline."""
    with transaction.atomic():
        locked = (
            Interview.objects.select_for_update().select_related("application").get(pk=interview.pk)
        )
        _ensure_scheduled(locked)
        if locked.application.status not in ACTIVE_STAGES:
            raise _invalid_stage(locked.application, "Changing an interview")
        changes = {}
        for field in INTERVIEW_EDITABLE_FIELDS:
            if field in data and data[field] != getattr(locked, field):
                old = getattr(locked, field)
                changes[field] = [str(_jsonable(old)), str(_jsonable(data[field]))]
                setattr(locked, field, data[field])
        if not changes:
            return locked
        if "scheduled_at" in changes:
            _check_future(locked.scheduled_at)
        if {"interviewer", "scheduled_at", "duration_min"} & changes.keys():
            check_interviewer(locked.interviewer, locked.company_id)
            _lock_interviewer(locked.interviewer)
            _check_no_overlap(
                locked.interviewer, locked.scheduled_at, locked.duration_min, exclude_pk=locked.pk
            )
        locked.save()
        log_action(
            actor=actor,
            action="interview.updated",
            entity="Interview",
            entity_id=locked.pk,
            changes=changes,
            ip=ip,
            company_id=locked.company_id,
        )
    return locked


def delete_interview(*, interview: Interview, actor, ip=None) -> None:
    """Only a still-scheduled interview can be deleted (otherwise it is history)."""
    with transaction.atomic():
        locked = Interview.objects.select_for_update().get(pk=interview.pk)
        _ensure_scheduled(locked)
        pk, company_id, application_id = locked.pk, locked.company_id, locked.application_id
        locked.delete()
        log_action(
            actor=actor,
            action="interview.deleted",
            entity="Interview",
            entity_id=pk,
            changes={"application": application_id},
            ip=ip,
            company_id=company_id,
        )


def _move_started_interview(interview: Interview, to: str, actor, ip, **kw) -> Interview:
    """D-26: complete / no_show only once the interview has started (now ≥ scheduled_at).
    Checked on the locked row; a non-scheduled interview falls through to invalid_transition."""
    with transaction.atomic():
        locked = Interview.objects.select_for_update().get(pk=interview.pk)
        if locked.status == InterviewStatus.SCHEDULED and timezone.now() < locked.scheduled_at:
            local = timezone.localtime(locked.scheduled_at)
            raise BusinessRuleError(
                "interview_not_started",
                f"This interview starts at {local:%d %b %Y %H:%M} (EAT); "
                "it can be completed or marked as no-show only from then.",
            )
        return _move(interview, to, actor, INTERVIEW_TRANSITIONS, ip, **kw)


def complete_interview(
    *, interview: Interview, actor, feedback: str, rating: int | None, ip=None
) -> Interview:
    """scheduled → completed with feedback (required) and rating 1–5; not before the start (D-26)."""
    feedback = (feedback or "").strip()
    errors = {}
    if not feedback:
        errors["feedback"] = ["Feedback is required to complete an interview."]
    if rating is None or not 1 <= rating <= 5:
        errors["rating"] = ["Rating must be between 1 and 5."]
    if errors:
        raise ValidationError(errors)
    return _move_started_interview(
        interview,
        InterviewStatus.COMPLETED,
        actor,
        ip,
        action="interview.completed",
        extra_changes={"rating": rating},
        set_fields={"feedback": feedback, "rating": rating},
    )


def cancel_interview(*, interview: Interview, actor, ip=None) -> Interview:
    return _move(
        interview, InterviewStatus.CANCELLED, actor, INTERVIEW_TRANSITIONS, ip, action="interview.cancelled"
    )


def no_show_interview(*, interview: Interview, actor, ip=None) -> Interview:
    """Not before the start (D-26)."""
    return _move_started_interview(interview, InterviewStatus.NO_SHOW, actor, ip, action="interview.no_show")


# --- offers (F05, BR-09…BR-13) -----------------------------------------------------------------------

OFFER_VALIDITY = timedelta(days=7)
OFFER_DECLINED_REASON = "offer_declined"
OFFER_EXPIRED_REASON = "offer_expired"


def _offer_not_allowed(message: str, fields: dict | None = None) -> BusinessRuleError:
    return BusinessRuleError("offer_not_allowed", message, fields=fields)


def _check_start_date(start_date) -> None:
    if start_date < business_today():
        raise ValidationError({"start_date": ["The start date must be today or later."]})


def _check_salary_in_range(job: Job, salary) -> None:
    if not job.salary_min <= salary <= job.salary_max:
        raise _offer_not_allowed(
            f"The salary must be within the job's range ({job.salary_min}–{job.salary_max}).",
            fields={"salary": [f"Must be between {job.salary_min} and {job.salary_max}."]},
        )


def create_offer(*, application: Application, actor, salary, start_date, ip=None) -> Offer:
    """BR-09: application in `interview` with ≥ 1 completed interview, no other offer for it,
    salary within the job's range → a `draft` offer. Otherwise offer_not_allowed (409)."""
    _check_start_date(start_date)
    with transaction.atomic():
        locked = (
            Application.objects.select_for_update().select_related("job").get(pk=application.pk)
        )
        if locked.status != ApplicationStatus.INTERVIEW:
            raise _offer_not_allowed(
                f"An offer needs an application in the interview stage; it is '{locked.status}'."
            )
        if not locked.interviews.filter(status=InterviewStatus.COMPLETED).exists():
            raise _offer_not_allowed("An offer needs at least one completed interview.")
        if Offer.objects.filter(application=locked).exists():
            raise _offer_not_allowed("This application already has an offer.")
        _check_salary_in_range(locked.job, salary)

        offer = Offer.objects.create(
            company_id=locked.company_id,
            application=locked,
            salary=salary,
            start_date=start_date,
            status=OfferStatus.DRAFT,
            created_by=actor,
        )
        log_action(
            actor=actor,
            action="offer.created",
            entity="Offer",
            entity_id=offer.pk,
            changes={"application": locked.pk, "salary": str(salary), "start_date": str(start_date)},
            ip=ip,
            company_id=locked.company_id,
        )
    return offer


def update_offer(*, offer: Offer, actor, data: dict, ip=None) -> Offer:
    """D-20: salary / start_date change only while `draft`; salary re-checked (BR-09)."""
    with transaction.atomic():
        locked = (
            Offer.objects.select_for_update().select_related("application__job").get(pk=offer.pk)
        )
        if locked.status != OfferStatus.DRAFT:
            raise BusinessRuleError(
                "invalid_transition",
                f"Only draft offers can be changed; this one is '{locked.status}'.",
            )
        changes = {}
        if "start_date" in data and data["start_date"] != locked.start_date:
            _check_start_date(data["start_date"])
            changes["start_date"] = [str(locked.start_date), str(data["start_date"])]
            locked.start_date = data["start_date"]
        if "salary" in data and data["salary"] != locked.salary:
            _check_salary_in_range(locked.application.job, data["salary"])
            changes["salary"] = [str(locked.salary), str(data["salary"])]
            locked.salary = data["salary"]
        if changes:
            locked.save()
            log_action(
                actor=actor,
                action="offer.updated",
                entity="Offer",
                entity_id=locked.pk,
                changes=changes,
                ip=ip,
                company_id=locked.company_id,
            )
    return locked


def submit_offer(*, offer: Offer, actor, ip=None) -> Offer:
    """HR: draft → pending_approval."""
    return _move(
        offer, OfferStatus.PENDING_APPROVAL, actor, OFFER_TRANSITIONS, ip, action="offer.submitted"
    )


def approve_offer(*, offer: Offer, actor, ip=None) -> Offer:
    """HR: pending_approval → approved (BR-10: required before send). D-22: the approver may be
    the HR user who submitted it (known limitation)."""
    return _move(
        offer,
        OfferStatus.APPROVED,
        actor,
        OFFER_TRANSITIONS,
        ip,
        action="offer.approved",
        set_fields={"approved_by": actor, "approved_at": timezone.now()},
    )


def send_offer(*, offer: Offer, actor, ip=None) -> Offer:
    """HR: approved → sent; expires_at = sent_at + 7 days (BR-10); application → offered."""
    now = timezone.now()
    with transaction.atomic():
        _move(
            offer,
            OfferStatus.SENT,
            actor,
            OFFER_TRANSITIONS,
            ip,
            action="offer.sent",
            set_fields={"sent_at": now, "expires_at": now + OFFER_VALIDITY},
        )
        transition(
            offer.application,
            ApplicationStatus.OFFERED,
            actor,
            APPLICATION_TRANSITIONS,
            ip=ip,
            extra_changes={"offer": offer.pk},
        )
    return offer


def is_expired(offer: Offer, now=None) -> bool:
    """A sent offer past its expires_at (even before its status has been updated)."""
    return (
        offer.status == OfferStatus.SENT
        and offer.expires_at is not None
        and (now or timezone.now()) > offer.expires_at
    )


def _reject_application(application: Application, reason: str, actor, ip=None) -> None:
    """Offer declined / expired → application rejected with that reason (BR-12, D-21)."""
    if ApplicationStatus.REJECTED in APPLICATION_TRANSITIONS.get(application.status, ()):
        move_application(
            application=application, to=ApplicationStatus.REJECTED, actor=actor, reason=reason, ip=ip
        )


def _expire_locked(offer: Offer, actor, ip=None) -> None:
    """sent → expired; application → rejected (offer_expired). Caller holds the offer lock."""
    transition(offer, OfferStatus.EXPIRED, actor, OFFER_TRANSITIONS, ip=ip, action="offer.expired")
    _reject_application(offer.application, OFFER_EXPIRED_REASON, actor, ip)


def _offer_expired_error(offer: Offer) -> BusinessRuleError:
    return BusinessRuleError(
        "offer_expired", f"This offer expired at {offer.expires_at:%Y-%m-%d %H:%M} UTC."
    )


def expire_due_offers(*, now=None, actor=None) -> int:
    """D-21: expire every sent offer past expires_at, in all companies (`manage.py
    expire_offers`, e.g. from cron). Returns the number of offers expired."""
    now = now or timezone.now()
    count = 0
    due = list(
        Offer.objects.filter(status=OfferStatus.SENT, expires_at__lt=now).values_list("pk", flat=True)
    )
    for pk in due:
        with transaction.atomic():
            offer = Offer.objects.select_for_update().select_related("application").get(pk=pk)
            if is_expired(offer, now):  # re-checked under the lock (may have been accepted)
                _expire_locked(offer, actor)
                count += 1
    return count


@dataclass
class AcceptResult:
    offer: Offer
    application: Application
    employee: object | None = None  # the Employee created by on_offer_accepted (S2)
    # Only on the FIRST successful accept; an idempotent repeat returns None (BR-11, BR-36).
    temp_password: str | None = None


def _accept_result(offer: Offer, temp_password: str | None = None) -> AcceptResult:
    return AcceptResult(
        offer=offer,
        application=offer.application,
        employee=getattr(offer, "employee", None),  # reverse 1:1; missing → None
        temp_password=temp_password,
    )


def accept_offer(offer_id: int, actor, ip=None) -> AcceptResult:
    """Accept an offer on the candidate's behalf (HR). Integration contract for S2 (SPEC §5).

    Idempotent. Locks the offer row (select_for_update) inside transaction.atomic.
    - already accepted              -> return the previous AcceptResult, create nothing (200)
    - declined / expired / not sent -> BusinessRuleError invalid_transition (409)
    - now > expires_at              -> set status expired (committed; the application is rejected
                                       with reason offer_expired, D-21), then
                                       BusinessRuleError offer_expired (409)
    - otherwise: offer -> accepted, application -> hired, close_job_if_filled(job),
      then on_offer_accepted(offer, actor) in the SAME transaction; an exception there rolls
      back the whole acceptance.
    """
    temp_password = None
    with transaction.atomic():
        offer = (
            Offer.objects.select_for_update().select_related("application__job").get(pk=offer_id)
        )
        if offer.status == OfferStatus.ACCEPTED:
            return _accept_result(offer)
        if offer.status != OfferStatus.SENT:
            raise BusinessRuleError(
                "invalid_transition", f"Offer cannot be accepted from '{offer.status}'."
            )
        expired = is_expired(offer)
        if expired:
            _expire_locked(offer, actor, ip)
        else:
            transition(
                offer, OfferStatus.ACCEPTED, actor, OFFER_TRANSITIONS, ip=ip, action="offer.accepted"
            )
            offer.responded_at = timezone.now()
            offer.save(update_fields=["responded_at", "updated_at"])
            transition(
                offer.application,
                ApplicationStatus.HIRED,
                actor,
                APPLICATION_TRANSITIONS,
                ip=ip,
                extra_changes={"offer": offer.pk},
            )
            close_job_if_filled(offer.application.job, actor, ip)
            _employee, temp_password = on_offer_accepted(offer, actor)
    # Raised outside the atomic block so that the `expired` status stays committed.
    if expired:
        raise _offer_expired_error(offer)
    return _accept_result(offer, temp_password)


def on_offer_accepted(offer: Offer, actor):
    """Workflow step 5 (BR-14), called by accept_offer inside its transaction: User (EMPLOYEE,
    temporary password, must_change_password) + Employee (`onboarding`) + onboarding tasks via
    employees.create_employee. email_in_use (409) or any other exception rolls back the whole
    acceptance. Returns (employee, temp_password)."""
    application = offer.application
    job = application.job
    candidate = application.candidate
    manager = Employee.objects.filter(company_id=offer.company_id, user_id=job.hiring_manager_id).first()
    employee, temp_password = create_employee(
        offer.company,
        full_name=candidate.full_name,
        email=candidate.email,
        role=Role.EMPLOYEE,
        department=job.department,
        job_title=job.title,
        manager=manager,
        hire_date=offer.start_date,
        base_salary=offer.salary,  # both monthly (D-24)
        offer=offer,
        actor=actor,
    )
    log_action(
        actor=actor,
        action="offer.on_accepted",
        entity="Offer",
        entity_id=offer.pk,
        changes={"application": application.pk, "employee": employee.pk},
        company_id=offer.company_id,
    )
    return employee, temp_password


def decline_offer(*, offer: Offer, actor, ip=None) -> Offer:
    """HR on the candidate's behalf: sent → declined; application → rejected (reason
    offer_declined); the job stays open (BR-12). Past expires_at → expired + offer_expired."""
    with transaction.atomic():
        locked = Offer.objects.select_for_update().select_related("application").get(pk=offer.pk)
        expired = is_expired(locked)
        if expired:
            _expire_locked(locked, actor, ip)
        else:
            transition(
                locked, OfferStatus.DECLINED, actor, OFFER_TRANSITIONS, ip=ip, action="offer.declined"
            )
            locked.responded_at = timezone.now()
            locked.save(update_fields=["responded_at", "updated_at"])
            _reject_application(locked.application, OFFER_DECLINED_REASON, actor, ip)
    if expired:
        raise _offer_expired_error(locked)
    return locked


def offer_letter(offer: Offer) -> dict:
    """Data for the HTML print view of the offer letter (D-10: no PDF)."""
    application = offer.application
    job = application.job
    return {
        "offer_id": offer.pk,
        "status": offer.status,
        "company_name": offer.company.name,
        "candidate_name": application.candidate.full_name,
        "candidate_email": application.candidate.email,
        "job_title": job.title,
        "department": job.department.name,
        "salary": offer.salary,
        "currency": "USD",
        "start_date": offer.start_date,
        "sent_at": offer.sent_at,
        "expires_at": offer.expires_at,
    }
