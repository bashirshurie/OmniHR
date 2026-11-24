"""Offboarding workflow (F12; BR-32, BR-36, D-48…D-52). Views stay thin; every rule lives here.

Lock order: offboarding row → employee row → leave requests / balances → attendance."""

from datetime import date

from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Role, User
from apps.accounts.services import revoke_all_sessions
from apps.attendance.services import close_employee_attendance
from apps.audit.services import log_action
from apps.core.exceptions import BusinessRuleError
from apps.core.transitions import transition
from apps.employees.models import EMPLOYEE_TRANSITIONS, Employee, EmployeeStatus
from apps.leave.services import settle_leave_on_exit
from apps.recruitment.services import business_today

from .models import (
    CHECKLIST_KEYS,
    MANAGER_ITEMS,
    OFFBOARDING_TRANSITIONS,
    Offboarding,
    OffboardingStatus,
    new_checklist,
)

INITIABLE_EMPLOYEE_STATUSES = (EmployeeStatus.ONBOARDING, EmployeeStatus.ACTIVE)


def _forbidden(message: str) -> BusinessRuleError:
    return BusinessRuleError("forbidden", message, status=403)


def _field_error(field: str, message: str) -> BusinessRuleError:
    return BusinessRuleError("validation_error", message, fields={field: [message]}, status=400)


def is_manager_of(user, employee: Employee) -> bool:
    return (
        user.role == Role.HIRING_MANAGER
        and employee.manager_id is not None
        and employee.manager.user_id == user.pk
    )


def _audit(offboarding: Offboarding, actor, action: str, changes: dict, ip=None):
    log_action(
        actor=actor,
        action=action,
        entity="Offboarding",
        entity_id=offboarding.pk,
        changes=changes,
        ip=ip,
        company_id=offboarding.company_id,
    )


def _lock(offboarding) -> Offboarding:
    return (
        Offboarding.objects.select_for_update(of=("self",))
        .select_related("employee__manager", "employee__user")
        .get(pk=getattr(offboarding, "pk", offboarding))
    )


# --- initiate (D-48) -------------------------------------------------------------------------


def initiate(*, actor, employee: Employee, last_day: date, reason: str, notes: str = "", ip=None) -> Offboarding:
    """HR or the employee's manager; never oneself. Employee onboarding/active → offboarding.
    last_day ≥ hire_date; a manager only today or later (HR may record a past date). A cancelled
    offboarding of the employee is re-initiated with a fresh checklist (1:1 record)."""
    if employee.user_id == actor.pk:
        raise _forbidden("You cannot offboard yourself.")
    if actor.role != Role.HR_ADMIN and not is_manager_of(actor, employee):
        raise _forbidden("Only HR or the employee's manager can start an offboarding.")
    if last_day < employee.hire_date:
        raise _field_error("last_day", "The last day cannot be before the hire date.")
    if actor.role != Role.HR_ADMIN and last_day < business_today():
        raise _field_error("last_day", "The last day must be today or later.")

    with transaction.atomic():
        employee = Employee.objects.select_for_update().get(pk=employee.pk)
        existing = Offboarding.objects.select_for_update().filter(employee=employee).first()
        if existing is not None and existing.status != OffboardingStatus.CANCELLED:
            raise BusinessRuleError(
                "invalid_transition", f"This employee already has an offboarding ({existing.status})."
            )
        if employee.status not in INITIABLE_EMPLOYEE_STATUSES:
            raise BusinessRuleError(
                "employee_not_eligible",
                f"Employee is {employee.status}; only onboarding or active employees can be offboarded.",
            )
        values = {"last_day": last_day, "reason": reason, "notes": notes, "checklist": new_checklist()}
        if existing is None:
            offboarding = Offboarding.objects.create(
                company_id=employee.company_id, employee=employee, initiated_by=actor, **values
            )
            _audit(
                offboarding,
                actor,
                "offboarding.initiated",
                {"employee": employee.pk, "last_day": str(last_day), "reason": reason, "status": OffboardingStatus.INITIATED},
                ip,
            )
        else:
            for name, value in values.items():
                setattr(existing, name, value)
            existing.initiated_by = actor
            existing.save(update_fields=[*values, "initiated_by", "updated_at"])
            offboarding = transition(
                existing,
                OffboardingStatus.INITIATED,
                actor,
                OFFBOARDING_TRANSITIONS,
                ip=ip,
                extra_changes={"last_day": str(last_day), "reason": reason},
            )
        transition(employee, EmployeeStatus.OFFBOARDING, actor, EMPLOYEE_TRANSITIONS, ip=ip)
    return offboarding


# --- checklist ---------------------------------------------------------------------------------


def can_tick(user, offboarding: Offboarding, key: str) -> bool:
    if user.role == Role.HR_ADMIN:
        return offboarding.employee.user_id != user.pk
    return key in MANAGER_ITEMS and is_manager_of(user, offboarding.employee)


def complete_item(offboarding: Offboarding, key: str, actor, ip=None) -> Offboarding:
    """HR ticks any item; the employee's manager only handover / equipment (D-48). Ticking a done
    item again is a no-op. Only while initiated."""
    if key not in CHECKLIST_KEYS:
        raise _field_error("key", f"Unknown checklist item '{key}'.")
    with transaction.atomic():
        offboarding = _lock(offboarding)
        if not can_tick(actor, offboarding, key):
            raise _forbidden("You cannot complete this checklist item.")
        if offboarding.status != OffboardingStatus.INITIATED:
            raise BusinessRuleError(
                "invalid_transition", f"The checklist can only change while the offboarding is initiated (it is {offboarding.status})."
            )
        item = next(i for i in offboarding.checklist if i["key"] == key)
        if item["done"]:
            return offboarding
        item.update(done=True, done_by=actor.pk, done_by_name=actor.full_name, done_at=timezone.now().isoformat())
        offboarding.save(update_fields=["checklist", "updated_at"])
        _audit(offboarding, actor, "offboarding.item_completed", {"item": key}, ip)
    return offboarding


# --- complete / cancel (BR-32) -------------------------------------------------------------------


def complete(offboarding: Offboarding, actor, ip=None) -> Offboarding:
    """HR only, on/after last_day (else invalid_transition), every item done (else
    checklist_incomplete). One transaction: employee → terminated, user deactivated and every
    refresh token blacklisted, leave settled (D-51), open attendance closed. Nothing is deleted."""
    if actor.role != Role.HR_ADMIN:
        raise _forbidden("Only HR can complete an offboarding.")
    with transaction.atomic():
        offboarding = _lock(offboarding)
        if offboarding.employee.user_id == actor.pk:
            raise _forbidden("You cannot complete your own offboarding.")
        if offboarding.status != OffboardingStatus.INITIATED:
            raise BusinessRuleError(
                "invalid_transition", f"Offboarding cannot move from '{offboarding.status}' to 'completed'."
            )
        today = business_today()
        if today < offboarding.last_day:
            raise BusinessRuleError(
                "invalid_transition",
                f"The offboarding can be completed on or after the last day ({offboarding.last_day}).",
            )
        open_items = offboarding.open_items
        if open_items:
            raise BusinessRuleError(
                "checklist_incomplete",
                f"{len(open_items)} checklist item(s) are still open.",
                fields={"checklist": open_items},
            )

        employee = Employee.objects.select_for_update().get(pk=offboarding.employee_id)
        leave = settle_leave_on_exit(employee, offboarding.last_day, actor, ip=ip)
        attendance_closed = close_employee_attendance(employee, actor, ip=ip)
        transition(employee, EmployeeStatus.TERMINATED, actor, EMPLOYEE_TRANSITIONS, ip=ip)

        user = User.objects.select_for_update().get(pk=employee.user_id)
        user.is_active = False
        user.save(update_fields=["is_active", "updated_at"])
        sessions = revoke_all_sessions(user)
        log_action(
            actor=actor,
            action="user.deactivated",
            entity="User",
            entity_id=user.pk,
            changes={"is_active": [True, False], "sessions_revoked": sessions, "reason": "offboarding"},
            ip=ip,
            company_id=user.company_id,
        )

        offboarding = transition(
            offboarding,
            OffboardingStatus.COMPLETED,
            actor,
            OFFBOARDING_TRANSITIONS,
            ip=ip,
            set_fields={"completed_by": actor, "completed_at": timezone.now()},
            extra_changes={
                "leave_cancelled": leave["cancelled"],
                "leave_truncated": leave["truncated"],
                "attendance_closed": attendance_closed,
            },
        )
    return offboarding


def cancel(offboarding: Offboarding, actor, ip=None) -> Offboarding:
    """HR, before completion: offboarding → cancelled, employee → active (D-48)."""
    if actor.role != Role.HR_ADMIN:
        raise _forbidden("Only HR can cancel an offboarding.")
    with transaction.atomic():
        offboarding = _lock(offboarding)
        if offboarding.employee.user_id == actor.pk:
            raise _forbidden("You cannot cancel your own offboarding.")
        offboarding = transition(offboarding, OffboardingStatus.CANCELLED, actor, OFFBOARDING_TRANSITIONS, ip=ip)
        employee = Employee.objects.select_for_update().get(pk=offboarding.employee_id)
        transition(employee, EmployeeStatus.ACTIVE, actor, EMPLOYEE_TRANSITIONS, ip=ip)
    return offboarding
