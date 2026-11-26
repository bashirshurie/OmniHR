"""Employees & onboarding business logic (F06, F07; BR-14, BR-15, BR-16, BR-36, D-27…D-32).

`create_employee` is the only way an Employee is created (HR API, offer acceptance, seed)."""

import logging
import re
import secrets
from datetime import timedelta
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.models import Role, User, normalize_email
from apps.audit.services import log_action
from apps.core.exceptions import BusinessRuleError
from apps.core.transitions import transition
from apps.organization.models import Company

from .models import EMPLOYEE_TRANSITIONS, Employee, EmployeeStatus, OnboardingTask, OwnerRole

email_logger = logging.getLogger("omnihr.email")

TEMP_PASSWORD_BYTES = 12  # token_urlsafe(12) → 16 characters

# (title, owner_role, required, due in days after hire_date)
ONBOARDING_TEMPLATE = [
    ("Sign employment contract", OwnerRole.HR_ADMIN, True, 0),
    ("Create system accounts", OwnerRole.HR_ADMIN, True, 1),
    ("Set up payroll details", OwnerRole.HR_ADMIN, True, 3),
    ("Team introduction and buddy assigned", OwnerRole.HIRING_MANAGER, True, 5),
    ("Read the employee handbook", OwnerRole.EMPLOYEE, True, 5),
    ("Complete my profile (phone and address)", OwnerRole.EMPLOYEE, True, 7),
]

# D-29 / D-32: what may be changed through PATCH employees/{id}/.
HR_EDITABLE_FIELDS = (
    "job_title",
    "department",
    "manager",
    "base_salary",
    "hire_date",
    "phone",
    "address",
)
SELF_EDITABLE_FIELDS = ("phone", "address")


def _jsonable(value):
    if hasattr(value, "pk"):
        return value.pk
    if isinstance(value, Decimal):
        return str(value)
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def _forbidden(message="You do not have permission to perform this action."):
    return PermissionDenied(message, code="forbidden")


# --- employee_no (BR-16) -----------------------------------------------------------------------------


def employee_no_prefix(company: Company) -> str:
    """First 3 letters of the company slug, upper-cased: omniteckno → OMN, horizon → HOR."""
    letters = re.sub(r"[^A-Za-z0-9]", "", company.slug)
    return (letters[:3] or "EMP").upper()


def next_employee_no(company: Company) -> str:
    """Next `<PREFIX>-0001` number of the company. Must run inside a transaction: the Company row
    is locked (SELECT … FOR UPDATE) so two concurrent hires cannot get the same number."""
    Company.objects.select_for_update().only("pk").get(pk=company.pk)
    prefix = employee_no_prefix(company)
    numbers = Employee.objects.filter(company=company).values_list("employee_no", flat=True)
    highest = 0
    for value in numbers:
        _, _, tail = value.rpartition("-")
        if tail.isdigit():
            highest = max(highest, int(tail))
    return f"{prefix}-{highest + 1:04d}"


# --- create (BR-14, BR-36, D-30) ---------------------------------------------------------------------


def _email_in_use(email: str) -> BusinessRuleError:
    return BusinessRuleError(
        "email_in_use",
        f"The email {email} already belongs to another account.",
        fields={"email": ["This email is already in use."]},
    )


def _user_for(company, *, email: str, full_name: str, role: str) -> tuple[User, str | None]:
    """Existing same-company user without an Employee → linked as is (D-30). Otherwise a new
    user with a random temporary password (returned once, stored only hashed)."""
    existing = User.objects.select_for_update().filter(email__iexact=email).first()
    if existing is not None:
        if existing.company_id != company.pk or Employee.objects.filter(user=existing).exists():
            raise _email_in_use(email)
        return existing, None

    temp_password = secrets.token_urlsafe(TEMP_PASSWORD_BYTES)
    user = User(
        company=company,
        email=email,
        full_name=full_name,
        role=role,
        is_active=True,
        must_change_password=True,
    )
    user.set_password(temp_password)
    try:
        with transaction.atomic():  # savepoint: a concurrent insert of the same email
            user.save()
    except IntegrityError as exc:
        raise _email_in_use(email) from exc
    return user, temp_password


def create_onboarding_tasks(employee: Employee) -> list[OnboardingTask]:
    return OnboardingTask.objects.bulk_create(
        OnboardingTask(
            company_id=employee.company_id,
            employee=employee,
            title=title,
            owner_role=owner_role,
            required=required,
            due_date=employee.hire_date + timedelta(days=days),
        )
        for title, owner_role, required, days in ONBOARDING_TEMPLATE
    )


def send_welcome_email(user: User) -> None:
    """A-05: simulated email. The temporary password is never logged (BR-36); HR sees it once."""
    email_logger.info("welcome email sent to %s", user.email)


def on_employee_created(employee: Employee, actor) -> None:
    """Extension point, called inside create_employee's transaction (BR-14): S3 grants the
    prorated leave balances of the hire year (D-33). Any exception rolls the hire back."""
    from apps.leave.services import grant_initial_balances  # leave depends on employees, not back

    balances = grant_initial_balances(employee, actor)
    log_action(
        actor=actor,
        action="employee.on_created",
        entity="Employee",
        entity_id=employee.pk,
        changes={
            "leave_balances": [
                {"leave_type": b.leave_type_id, "year": b.year, "entitled": str(b.entitled)} for b in balances
            ]
        },
        company_id=employee.company_id,
    )


def create_employee(
    company,
    *,
    full_name: str,
    email: str,
    role: str,
    department,
    job_title: str,
    manager,
    hire_date,
    base_salary,
    offer=None,
    actor,
    phone: str = "",
    address: str = "",
    ip=None,
) -> tuple[Employee, str | None]:
    """User (or linked existing user) + Employee (`onboarding`, generated employee_no) + the
    6 onboarding tasks + on_employee_created, in ONE transaction (BR-14). Returns the employee
    and the temporary password (None when an existing user was linked). Raises email_in_use."""
    email = normalize_email(email)
    for name, obj in (("department", department), ("manager", manager)):
        if obj is not None and obj.company_id != company.pk:  # defence in depth (BR-37)
            raise BusinessRuleError(
                "validation_error", "Invalid reference.", fields={name: ["Invalid pk."]}, status=400
            )

    with transaction.atomic():
        user, temp_password = _user_for(company, email=email, full_name=full_name, role=role)
        employee = Employee.objects.create(
            company=company,
            user=user,
            employee_no=next_employee_no(company),
            department=department,
            manager=manager,
            job_title=job_title,
            hire_date=hire_date,
            base_salary=base_salary,
            phone=phone,
            address=address,
            offer=offer,
            status=EmployeeStatus.ONBOARDING,
            created_by=actor if getattr(actor, "is_authenticated", False) else None,
        )
        create_onboarding_tasks(employee)
        log_action(
            actor=actor,
            action="employee.created",
            entity="Employee",
            entity_id=employee.pk,
            changes={
                "employee_no": employee.employee_no,
                "user": user.pk,
                "user_created": temp_password is not None,
                "department": department.pk,
                "manager": manager.pk if manager else None,
                "offer": offer.pk if offer else None,
            },
            ip=ip,
            company_id=company.pk,
        )
        on_employee_created(employee, actor)
        if temp_password is not None:
            # Simulated, so it is safe inside the transaction; a real mailer would use on_commit.
            send_welcome_email(user)
    return employee, temp_password


# --- update (D-29, D-32) -----------------------------------------------------------------------------


def editable_fields_for(user, employee: Employee) -> tuple[str, ...]:
    """HR: the D-29 set on every employee. Anyone else: phone/address on their own record only."""
    if user.role == Role.HR_ADMIN:
        return HR_EDITABLE_FIELDS
    if employee.user_id == user.pk:
        return SELF_EDITABLE_FIELDS
    return ()


def update_employee(*, employee: Employee, actor, data: dict, ip=None) -> Employee:
    """Apply already-validated changes (the serializer enforced the allowed set) and audit the
    before/after of the fields that actually changed (BR-36)."""
    if "manager" in data and data["manager"] is not None and data["manager"].pk == employee.pk:
        raise BusinessRuleError(
            "validation_error",
            "An employee cannot be their own manager.",
            fields={"manager": ["An employee cannot be their own manager."]},
            status=400,
        )
    with transaction.atomic():
        locked = Employee.objects.select_for_update().get(pk=employee.pk)
        changes = {}
        for name, value in data.items():
            before = getattr(locked, name)
            if before != value:
                changes[name] = [_jsonable(before), _jsonable(value)]
                setattr(locked, name, value)
        if changes:
            locked.save()
            log_action(
                actor=actor,
                action="employee.updated",
                entity="Employee",
                entity_id=locked.pk,
                changes=changes,
                ip=ip,
                company_id=locked.company_id,
            )
    return locked


# --- onboarding (F06, BR-15) -------------------------------------------------------------------------


def can_complete(user, task: OnboardingTask) -> bool:
    """EMPLOYEE tasks: the employee or HR. HIRING_MANAGER tasks: the employee's manager or HR.
    HR_ADMIN tasks: HR only."""
    if user.role == Role.HR_ADMIN:
        return True
    employee = task.employee
    if task.owner_role == OwnerRole.EMPLOYEE:
        return employee.user_id == user.pk
    if task.owner_role == OwnerRole.HIRING_MANAGER:
        return employee.manager_id is not None and employee.manager.user_id == user.pk
    return False


def complete_task(*, task: OnboardingTask, actor, ip=None) -> OnboardingTask:
    """Mark a task done (permission by owner_role → 403). Completing the last open required task
    moves the employee onboarding → active (BR-15). A done task cannot be completed again (409)."""
    if not can_complete(actor, task):
        raise _forbidden("You cannot complete this onboarding task.")
    with transaction.atomic():
        # Lock order: employee, then task — the "last required task" check cannot race.
        employee = Employee.objects.select_for_update().get(pk=task.employee_id)
        locked = OnboardingTask.objects.select_for_update().get(pk=task.pk)
        if locked.completed_at is not None:
            raise BusinessRuleError("invalid_transition", "This task is already completed.")
        locked.completed_at = timezone.now()
        locked.completed_by = actor
        locked.save(update_fields=["completed_at", "completed_by", "updated_at"])
        log_action(
            actor=actor,
            action="onboarding_task.completed",
            entity="OnboardingTask",
            entity_id=locked.pk,
            changes={"employee": employee.pk, "title": locked.title},
            ip=ip,
            company_id=locked.company_id,
        )
        open_required = OnboardingTask.objects.filter(
            employee=employee, required=True, completed_at__isnull=True
        ).exists()
        if not open_required and employee.status == EmployeeStatus.ONBOARDING:
            transition(
                employee,
                EmployeeStatus.ACTIVE,
                actor,
                EMPLOYEE_TRANSITIONS,
                ip=ip,
                action="employee.active",
                extra_changes={"reason": "onboarding_completed"},
            )
    return locked


REOPEN_REASON_MIN = 5


def can_reopen(user, task: OnboardingTask) -> bool:
    """D-58: HR Admin only, a completed task of an employee who has not left."""
    return (
        user.role == Role.HR_ADMIN
        and task.is_done
        and task.employee.status != EmployeeStatus.TERMINATED
    )


def reopen_task(*, task: OnboardingTask, actor, reason: str, ip=None) -> OnboardingTask:
    """D-58: HR re-opens a completed task to correct a mistake. Clears completed_at / completed_by
    (the old values and the reason stay in the audit entry). Progress is derived from the tasks, so
    it drops back by itself; the employee's status, user account, leave and payroll are not touched
    (an `active` employee stays active). Same lock order as complete_task (employee → task)."""
    if actor.role != Role.HR_ADMIN:
        raise _forbidden("Only HR can re-open an onboarding task.")
    reason = (reason or "").strip()
    if len(reason) < REOPEN_REASON_MIN:
        raise ValidationError(
            {"reason": [f"Give a reason of at least {REOPEN_REASON_MIN} characters."]}
        )
    with transaction.atomic():
        employee = Employee.objects.select_for_update().get(pk=task.employee_id)
        locked = OnboardingTask.objects.select_for_update().get(pk=task.pk)
        if employee.status == EmployeeStatus.TERMINATED:
            raise BusinessRuleError(
                "employee_not_eligible",
                "This employee has left; their onboarding checklist can no longer change.",
            )
        if locked.completed_at is None:
            raise BusinessRuleError("task_not_completed", "This task is not completed, so it cannot be re-opened.")
        previous_at, previous_by = locked.completed_at, locked.completed_by_id
        locked.completed_at = None
        locked.completed_by = None
        locked.save(update_fields=["completed_at", "completed_by", "updated_at"])
        log_action(
            actor=actor,
            action="onboarding_task.reopened",
            entity="OnboardingTask",
            entity_id=locked.pk,
            changes={
                "employee": employee.pk,
                "title": locked.title,
                "reason": reason,
                "completed_at": [previous_at.isoformat(), None],
                "completed_by": [previous_by, None],
            },
            ip=ip,
            company_id=locked.company_id,
        )
    return locked


def with_onboarding_counts(queryset):
    done = Q(onboarding_tasks__completed_at__isnull=False)
    required = Q(onboarding_tasks__required=True)
    return queryset.annotate(
        ob_total=Count("onboarding_tasks", distinct=True),
        ob_done=Count("onboarding_tasks", filter=done, distinct=True),
        ob_required_total=Count("onboarding_tasks", filter=required, distinct=True),
        ob_required_done=Count("onboarding_tasks", filter=required & done, distinct=True),
    )


def onboarding_progress(employee: Employee) -> dict:
    if hasattr(employee, "ob_total"):
        return {
            "done": employee.ob_done,
            "total": employee.ob_total,
            "required_done": employee.ob_required_done,
            "required_total": employee.ob_required_total,
        }
    tasks = list(employee.onboarding_tasks.values_list("required", "completed_at"))
    return {
        "done": sum(1 for _, at in tasks if at),
        "total": len(tasks),
        "required_done": sum(1 for req, at in tasks if req and at),
        "required_total": sum(1 for req, _ in tasks if req),
    }
