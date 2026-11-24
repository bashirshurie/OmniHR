"""Demo offboarding (fictional, F12). Idempotent and run after payroll; never touches an approved period.

- In progress: Peter Wekesa (active), initiated by his manager Mercy, last_day 15 Dec 2026, with
  the handover and access items done.
- Completed: Samuel Mwangi, a former employee created here (hired 2 Feb 2026, last_day 30 Sep
  2026). He is terminated and his user is inactive, so he counts in hires / exits but is not in the
  October / November 2026 payroll (his employment ended before October, D-52)."""

from datetime import date
from decimal import Decimal

from apps.accounts.models import Role, User
from apps.employees.models import Employee
from apps.employees.services import complete_task, create_employee
from apps.organization.models import Department

from . import services
from .models import CHECKLIST_KEYS, Offboarding, OffboardingReason

IN_PROGRESS_EMAIL = "peter@omnihr.demo"
IN_PROGRESS_LAST_DAY = date(2026, 12, 15)
FORMER_EMAIL = "samuel.former@omnihr.demo"
FORMER_NAME = "Samuel Mwangi"
FORMER_HIRE_DATE = date(2026, 2, 2)
FORMER_LAST_DAY = date(2026, 9, 30)


def _in_progress(company, hr: User) -> bool:
    employee = Employee.objects.select_related("manager__user").filter(company=company, user__email=IN_PROGRESS_EMAIL).first()
    if employee is None or Offboarding.objects.filter(employee=employee).exists():
        return False
    manager = employee.manager.user if employee.manager else hr
    offboarding = services.initiate(
        actor=manager,
        employee=employee,
        last_day=IN_PROGRESS_LAST_DAY,
        reason=OffboardingReason.RESIGNATION,
        notes="Relocating to Mombasa; resignation letter received.",
    )
    services.complete_item(offboarding, "handover", manager)
    services.complete_item(offboarding, "access", hr)
    return True


def _former(company, hr: User) -> bool:
    if Employee.objects.filter(company=company, user__email=FORMER_EMAIL).exists():
        return False
    manager = Employee.objects.filter(company=company, user__email="manager2@omnihr.demo").first()
    department, _ = Department.objects.get_or_create(company=company, name="Operations")
    employee, _ = create_employee(
        company,
        full_name=FORMER_NAME,
        email=FORMER_EMAIL,
        role=Role.EMPLOYEE,
        department=department,
        job_title="Logistics Assistant",
        manager=manager,
        hire_date=FORMER_HIRE_DATE,
        base_salary=Decimal("800"),
        actor=hr,
    )
    for task in employee.onboarding_tasks.order_by("due_date", "id"):
        complete_task(task=task, actor=hr)  # → active (BR-15)
    employee.refresh_from_db()
    offboarding = services.initiate(
        actor=hr,
        employee=employee,
        last_day=FORMER_LAST_DAY,  # HR may record a past date (D-48)
        reason=OffboardingReason.CONTRACT_END,
        notes="Fixed-term contract ended.",
    )
    for key in CHECKLIST_KEYS:
        services.complete_item(offboarding, key, hr)
    services.complete(offboarding, hr)
    return True


def seed_offboarding(company, hr: User) -> dict:
    return {"in_progress": _in_progress(company, hr), "completed": _former(company, hr)}
