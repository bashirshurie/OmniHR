"""Performance reviews (F11; BR-31, BR-36, D-49). Views stay thin; every rule lives here."""

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.models import Role
from apps.audit.services import log_action
from apps.core.exceptions import BusinessRuleError
from apps.core.transitions import transition
from apps.employees.models import Employee

from .calculations import overall_rating
from .models import PERIOD_RE, RATING_FIELDS, REVIEW_TRANSITIONS, Review, ReviewStatus

EDITABLE_FIELDS = ("period", *RATING_FIELDS, "goals", "strengths", "improvements")


def _forbidden(message: str) -> BusinessRuleError:
    return BusinessRuleError("forbidden", message, status=403)


def _field_errors(fields: dict, message="Some fields are invalid.") -> BusinessRuleError:
    return BusinessRuleError("validation_error", message, fields=fields, status=400)


def _duplicate(period: str) -> BusinessRuleError:
    return _field_errors(
        {"period": [f"This employee already has a review for {period}."]},
        f"This employee already has a review for {period}.",
    )


def is_period(value: str) -> bool:
    return bool(PERIOD_RE.match(value or ""))


def can_write(user, employee: Employee) -> bool:
    """Create / edit / submit: HR or the employee's manager, never one's own review (BR-31, D-49)."""
    if employee.user_id == user.pk:
        return False
    if user.role == Role.HR_ADMIN:
        return True
    return (
        user.role == Role.HIRING_MANAGER
        and employee.manager_id is not None
        and employee.manager.user_id == user.pk
    )


def _check_writer(actor, employee: Employee) -> None:
    if employee.user_id == actor.pk:
        raise _forbidden("You cannot review yourself.")
    if not can_write(actor, employee):
        raise _forbidden("Only HR or the employee's manager can write this review.")


def _audit(review: Review, actor, action: str, changes: dict, ip=None):
    log_action(
        actor=actor,
        action=action,
        entity="Review",
        entity_id=review.pk,
        changes=changes,
        ip=ip,
        company_id=review.company_id,
    )


def _recompute(review: Review) -> None:
    review.overall = overall_rating(*(getattr(review, name) for name in RATING_FIELDS))


def _duplicate_exists(employee: Employee, period: str, exclude_pk=None) -> bool:
    queryset = Review.objects.filter(company_id=employee.company_id, employee=employee, period=period)
    if exclude_pk is not None:
        queryset = queryset.exclude(pk=exclude_pk)
    return queryset.exists()


def _save_or_duplicate(review: Review, period: str, **kwargs) -> None:
    try:
        with transaction.atomic():
            review.save(**kwargs)
    except IntegrityError as exc:  # a concurrent create of the same period won the constraint
        if "review_company_employee_period_uq" in str(exc):
            raise _duplicate(period) from exc
        raise


def create_review(*, actor, employee: Employee, data: dict, ip=None) -> Review:
    """A draft review written by `actor` (the reviewer). Second review of the same period → 400."""
    _check_writer(actor, employee)
    period = data["period"]
    if _duplicate_exists(employee, period):
        raise _duplicate(period)
    review = Review(company_id=employee.company_id, employee=employee, reviewer=actor)
    for name in EDITABLE_FIELDS:
        if name in data:
            setattr(review, name, data[name])
    _recompute(review)
    with transaction.atomic():
        _save_or_duplicate(review, period)
        _audit(
            review,
            actor,
            "review.created",
            {"employee": employee.pk, "period": period, "status": ReviewStatus.DRAFT},
            ip,
        )
    return review


def _lock(review: Review) -> Review:
    return (
        Review.objects.select_for_update(of=("self",))
        .select_related("employee__manager", "employee__user")
        .get(pk=review.pk)
    )


def update_review(review: Review, actor, data: dict, ip=None) -> Review:
    """Draft only: submitted / acknowledged reviews are read-only (BR-31 → invalid_transition)."""
    with transaction.atomic():
        review = _lock(review)
        _check_writer(actor, review.employee)
        if review.status != ReviewStatus.DRAFT:
            raise BusinessRuleError("invalid_transition", f"A {review.status} review is read-only.")
        changes = {}
        for name in EDITABLE_FIELDS:
            if name in data and getattr(review, name) != data[name]:
                changes[name] = [getattr(review, name), data[name]]
                setattr(review, name, data[name])
        if "period" in changes and _duplicate_exists(review.employee, review.period, exclude_pk=review.pk):
            raise _duplicate(review.period)
        _recompute(review)
        if changes:
            _save_or_duplicate(review, review.period)
            _audit(review, actor, "review.updated", changes, ip)
    return review


def submit(review: Review, actor, ip=None) -> Review:
    """draft → submitted (read-only from now on). All four ratings are required."""
    with transaction.atomic():
        review = _lock(review)
        _check_writer(actor, review.employee)
        missing = [name for name in RATING_FIELDS if getattr(review, name) is None]
        if review.status == ReviewStatus.DRAFT and missing:
            raise _field_errors(
                {name: ["A rating from 1 to 5 is required to submit."] for name in missing},
                "Every rating is required before submitting.",
            )
        return transition(
            review,
            ReviewStatus.SUBMITTED,
            actor,
            REVIEW_TRANSITIONS,
            ip=ip,
            set_fields={"submitted_at": timezone.now()},
            extra_changes={"overall": str(review.overall)},
        )


def acknowledge(review: Review, actor, comment: str = "", ip=None) -> Review:
    """Only the reviewed employee, only once submitted; optional comment (BR-31)."""
    with transaction.atomic():
        review = _lock(review)
        if review.employee.user_id != actor.pk:
            raise _forbidden("Only the reviewed employee can acknowledge this review.")
        return transition(
            review,
            ReviewStatus.ACKNOWLEDGED,
            actor,
            REVIEW_TRANSITIONS,
            ip=ip,
            set_fields={"employee_comment": comment, "acknowledged_at": timezone.now()},
            extra_changes={"employee_comment": comment} if comment else None,
        )
