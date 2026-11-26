"""Employees and onboarding (F06, F07; BR-14…BR-16)."""

from django.conf import settings
from django.db import models

from apps.accounts.models import Role
from apps.core.models import TenantModel


class EmployeeStatus(models.TextChoices):
    ONBOARDING = "onboarding", "Onboarding"
    ACTIVE = "active", "Active"
    OFFBOARDING = "offboarding", "Offboarding"
    TERMINATED = "terminated", "Terminated"


# SPEC §5 state machine. onboarding → active is done by the system (BR-15); the rest by F12
# (offboarding initiate / complete / cancel, D-48).
EMPLOYEE_TRANSITIONS = {
    EmployeeStatus.ONBOARDING: (EmployeeStatus.ACTIVE, EmployeeStatus.OFFBOARDING),
    EmployeeStatus.ACTIVE: (EmployeeStatus.OFFBOARDING,),
    EmployeeStatus.OFFBOARDING: (EmployeeStatus.TERMINATED, EmployeeStatus.ACTIVE),
}


class OwnerRole(models.TextChoices):
    """Who is responsible for an onboarding task (a subset of accounts.Role)."""

    HR_ADMIN = Role.HR_ADMIN.value, "HR Admin"
    HIRING_MANAGER = Role.HIRING_MANAGER.value, "Hiring Manager"
    EMPLOYEE = Role.EMPLOYEE.value, "Employee"


class ImmutableFieldError(Exception):
    """Raised when code tries to change employee_no after it was assigned (BR-16)."""


class Employee(TenantModel):
    """One per User (1:1). `offer` links back to the hire (Candidate → Application → Offer →
    Employee), null for employees created directly by HR or by the seed."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="employee"
    )
    employee_no = models.CharField(max_length=20, editable=False)
    department = models.ForeignKey(
        "organization.Department", on_delete=models.PROTECT, related_name="employees"
    )
    manager = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="reports"
    )
    job_title = models.CharField(max_length=150)
    hire_date = models.DateField()
    base_salary = models.DecimalField(max_digits=12, decimal_places=2)  # per month (D-24)
    status = models.CharField(
        max_length=20, choices=EmployeeStatus.choices, default=EmployeeStatus.ONBOARDING
    )
    phone = models.CharField(max_length=30, blank=True, default="")
    address = models.CharField(max_length=255, blank=True, default="")
    offer = models.OneToOneField(
        "recruitment.Offer",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="employee",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )

    class Meta:
        ordering = ["employee_no", "id"]
        constraints = [
            models.UniqueConstraint(fields=["company", "employee_no"], name="employee_company_no_uq"),
            models.CheckConstraint(
                condition=models.Q(base_salary__gte=0), name="employee_base_salary_gte_0"
            ),
        ]
        indexes = [models.Index(fields=["status"], name="employee_status_idx")]

    def __str__(self):
        return f"{self.employee_no} {self.user.full_name}"

    def save(self, *args, **kwargs):
        # BR-16: employee_no never changes once assigned, whatever path (API, admin, shell).
        if self.pk is not None:
            stored = type(self)._default_manager.filter(pk=self.pk).values_list(
                "employee_no", flat=True
            ).first()
            if stored is not None and stored != self.employee_no:
                raise ImmutableFieldError("employee_no cannot be changed.")
        super().save(*args, **kwargs)


class OnboardingTask(TenantModel):
    """One checklist item (F06). Open while completed_at is null; HR can re-open a completed one
    (D-58, reason in the audit log)."""

    employee = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name="onboarding_tasks")
    title = models.CharField(max_length=150)
    owner_role = models.CharField(max_length=20, choices=OwnerRole.choices)
    required = models.BooleanField(default=True)
    due_date = models.DateField()
    completed_at = models.DateTimeField(null=True, blank=True)
    completed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )

    class Meta:
        ordering = ["due_date", "id"]
        indexes = [models.Index(fields=["employee"], name="onboarding_employee_idx")]

    def __str__(self):
        return self.title

    @property
    def is_done(self) -> bool:
        return self.completed_at is not None
