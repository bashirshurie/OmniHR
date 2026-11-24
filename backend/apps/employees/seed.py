"""Demo employees (fictional, D-12): every demo user gets an Employee record.

Idempotent: a user who already has an Employee is left untouched (status, tasks and edits made
during a demo survive a re-seed). Employees are created through services.create_employee (the
existing demo user is linked, D-30), and tasks are completed through services.complete_task, so
the seed follows the same rules as the API (BR-15)."""

from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

from apps.accounts.models import User
from apps.organization.models import Department
from apps.recruitment.services import business_today

from .models import Employee
from .services import complete_task, create_employee


@dataclass(frozen=True)
class EmployeeSpec:
    email: str
    department: str
    job_title: str
    salary: int  # monthly (D-24)
    hired_days_ago: int
    manager_email: str | None = None
    tasks_done: int | None = None  # None = all (→ active); otherwise that many, in due order
    phone: str = ""


# Managers come before their reports (the manager's Employee must exist). D-31: Amina manages
# Daniel, Mercy and Hassan.
OMNI_EMPLOYEES = [
    EmployeeSpec("hr@omnihr.demo", "Management", "HR Manager", 2500, 1100, phone="+254 700 000 101"),
    EmployeeSpec("manager@omnihr.demo", "Engineering", "Engineering Manager", 2400, 900, "hr@omnihr.demo"),
    EmployeeSpec("manager2@omnihr.demo", "Operations", "Operations Manager", 2000, 820, "hr@omnihr.demo"),
    EmployeeSpec("payroll@omnihr.demo", "Finance", "Payroll Officer", 1500, 640, "hr@omnihr.demo"),
    EmployeeSpec("employee@omnihr.demo", "Engineering", "Software Engineer", 1600, 400, "manager@omnihr.demo"),
    EmployeeSpec("brian@omnihr.demo", "Engineering", "Backend Developer", 1900, 300, "manager@omnihr.demo"),
    EmployeeSpec("zainab@omnihr.demo", "Engineering", "QA Engineer", 1400, 3, "manager@omnihr.demo", tasks_done=2),
    EmployeeSpec("peter@omnihr.demo", "Operations", "Operations Officer", 950, 500, "manager2@omnihr.demo"),
    EmployeeSpec("amani@omnihr.demo", "Operations", "Customer Support Agent", 650, 210, "manager2@omnihr.demo"),
    EmployeeSpec("lucy@omnihr.demo", "Finance", "Accountant", 1300, 365, "hr@omnihr.demo"),
]  # fmt: skip

HORIZON_EMPLOYEES = [
    EmployeeSpec("hr@horizon.demo", "Management", "HR Manager", 1800, 700),
    EmployeeSpec("employee@horizon.demo", "Fleet Operations", "Fleet Coordinator", 850, 250, "hr@horizon.demo"),
]  # fmt: skip


def _seed_company(company, specs: list[EmployeeSpec], hr: User) -> dict:
    today = business_today()
    counts = {"employees": 0, "created": 0}
    for spec in specs:
        user = User.objects.get(email=spec.email)
        counts["employees"] += 1
        if Employee.objects.filter(user=user).exists():
            continue
        department, _ = Department.objects.get_or_create(company=company, name=spec.department)
        manager = (
            Employee.objects.get(user__email=spec.manager_email) if spec.manager_email else None
        )
        employee, _ = create_employee(
            company,
            full_name=user.full_name,
            email=user.email,
            role=user.role,
            department=department,
            job_title=spec.job_title,
            manager=manager,
            hire_date=today - timedelta(days=spec.hired_days_ago),
            base_salary=Decimal(spec.salary),
            phone=spec.phone,
            actor=hr,
        )
        counts["created"] += 1
        tasks = list(employee.onboarding_tasks.order_by("due_date", "id"))
        done = len(tasks) if spec.tasks_done is None else spec.tasks_done
        for task in tasks[:done]:
            complete_task(task=task, actor=hr)  # HR may complete every owner_role
    return counts


def seed_employees(*, omniteckno, horizon, users: dict) -> dict:
    """`users` must hold the HR user of each company under "hr" and "horizon_hr"."""
    return {
        omniteckno.name: _seed_company(omniteckno, OMNI_EMPLOYEES, users["hr"]),
        horizon.name: _seed_company(horizon, HORIZON_EMPLOYEES, users["horizon_hr"]),
    }
