"""Payroll (F10; BR-26…BR-30). Simulated (A-04): nothing is paid, no bank is involved.

BR-29 lock, defence in depth: services refuse writes to an approved period; `save()`/`delete()`
and the QuerySets below refuse them too; a PostgreSQL trigger (migration 0002) refuses UPDATE /
DELETE of an approved period and INSERT / UPDATE / DELETE of its inputs, whatever the path."""

from django.conf import settings
from django.db import models

from apps.core.exceptions import BusinessRuleError
from apps.core.models import TenantModel

from .calculations import prorated_base


class PayrollStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    IN_REVIEW = "in_review", "In review"
    APPROVED = "approved", "Approved"


# SPEC §5: draft → in_review → approved 🔒 · in_review → draft (return).
PAYROLL_TRANSITIONS = {
    PayrollStatus.DRAFT: (PayrollStatus.IN_REVIEW,),
    PayrollStatus.IN_REVIEW: (PayrollStatus.APPROVED, PayrollStatus.DRAFT),
}

LOCKED_MESSAGE = "This payroll period is approved and locked; it cannot be changed."


def payroll_locked() -> BusinessRuleError:
    return BusinessRuleError("payroll_locked", LOCKED_MESSAGE)


class CompanyMismatchError(ValueError):
    """A PayrollInput whose employee or period belongs to another company (BR-37)."""


class PayrollPeriodQuerySet(models.QuerySet):
    def _refuse_approved(self):
        if self.filter(status=PayrollStatus.APPROVED).exists():
            raise payroll_locked()

    def update(self, **kwargs):
        self._refuse_approved()
        return super().update(**kwargs)

    def delete(self):
        self._refuse_approved()
        return super().delete()


class PayrollPeriod(TenantModel):
    """One per company and month (BR-26). `month` is the first day of the month."""

    month = models.DateField()
    status = models.CharField(max_length=20, choices=PayrollStatus.choices, default=PayrollStatus.DRAFT)
    prepared_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    submitted_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    return_note = models.TextField(blank=True, default="")

    objects = PayrollPeriodQuerySet.as_manager()

    class Meta:
        ordering = ["-month", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["company", "month"], name="payroll_period_company_month_uq"),
            models.CheckConstraint(condition=models.Q(month__day=1), name="payroll_period_month_first_day"),
        ]
        indexes = [models.Index(fields=["status"], name="payroll_period_status_idx")]

    def __str__(self):
        return f"{self.month:%Y-%m} ({self.status})"

    @property
    def is_locked(self) -> bool:
        return self.status == PayrollStatus.APPROVED

    def _stored_status(self):
        if self.pk is None:
            return None
        return type(self)._base_manager.filter(pk=self.pk).values_list("status", flat=True).first()

    def save(self, *args, **kwargs):
        if self._stored_status() == PayrollStatus.APPROVED:
            raise payroll_locked()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self._stored_status() == PayrollStatus.APPROVED:
            raise payroll_locked()
        return super().delete(*args, **kwargs)


class PayrollInputQuerySet(models.QuerySet):
    def _refuse_approved(self, target_period=None):
        if self.filter(period__status=PayrollStatus.APPROVED).exists():
            raise payroll_locked()
        if target_period is not None:
            target_id = getattr(target_period, "pk", target_period)
            if PayrollPeriod._base_manager.filter(pk=target_id, status=PayrollStatus.APPROVED).exists():
                raise payroll_locked()

    def update(self, **kwargs):
        self._refuse_approved(kwargs.get("period", kwargs.get("period_id")))
        return super().update(**kwargs)

    def delete(self):
        self._refuse_approved()
        return super().delete()


class PayrollInput(TenantModel):
    """One employee's figures for a period (SPEC §5, §6). Auto fields come from S3 (attendance,
    leave) and the employee; `allowances`, `other_deductions` and `note` are entered by Payroll.
    The employee_* / department_name / job_title fields are a snapshot taken while the period is
    draft (D-42): payslips and exports read them, never the live employee."""

    period = models.ForeignKey(PayrollPeriod, on_delete=models.PROTECT, related_name="inputs")
    employee = models.ForeignKey("employees.Employee", on_delete=models.PROTECT, related_name="payroll_inputs")

    # Snapshot (D-42)
    employee_name = models.CharField(max_length=150)
    employee_no = models.CharField(max_length=20)
    department_name = models.CharField(max_length=100)
    job_title = models.CharField(max_length=150)

    # Auto (read-only through the API)
    working_days = models.PositiveSmallIntegerField()
    days_worked = models.PositiveSmallIntegerField()
    base = models.DecimalField(max_digits=12, decimal_places=2)  # monthly base salary (D-24)
    overtime_hours = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    overtime_pay = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    unpaid_days = models.DecimalField(max_digits=5, decimal_places=1, default=0)
    unpaid_deduction = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    gross = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    tax = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    net = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    # Manual (Payroll Officer, draft only — BR-28)
    allowances = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    other_deductions = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    note = models.CharField(max_length=500, blank=True, default="")

    objects = PayrollInputQuerySet.as_manager()

    class Meta:
        ordering = ["employee_no", "id"]
        constraints = [
            models.UniqueConstraint(fields=["period", "employee"], name="payroll_input_period_employee_uq"),
            models.CheckConstraint(condition=models.Q(net__gte=0), name="payroll_input_net_gte_0"),
            models.CheckConstraint(
                condition=models.Q(allowances__gte=0, other_deductions__gte=0),
                name="payroll_input_manual_amounts_gte_0",
            ),
        ]
        indexes = [models.Index(fields=["employee"], name="payroll_input_employee_idx")]

    def __str__(self):
        return f"{self.employee_no} {self.period_id}"

    @property
    def prorated_base(self):
        return prorated_base(self.base, self.working_days, self.days_worked)

    def _period_status(self, period_id):
        return PayrollPeriod._base_manager.filter(pk=period_id).values_list("status", flat=True).first()

    def _check_company(self):
        from apps.employees.models import Employee

        period_company = PayrollPeriod._base_manager.filter(pk=self.period_id).values_list(
            "company_id", flat=True
        ).first()
        employee_company = Employee._base_manager.filter(pk=self.employee_id).values_list(
            "company_id", flat=True
        ).first()
        if not (self.company_id == period_company == employee_company):
            raise CompanyMismatchError("Payroll input, period and employee must belong to the same company.")

    def save(self, *args, **kwargs):
        if self._period_status(self.period_id) == PayrollStatus.APPROVED:
            raise payroll_locked()
        if self.pk is not None:
            stored_period = type(self)._base_manager.filter(pk=self.pk).values_list("period_id", flat=True).first()
            if stored_period is not None and self._period_status(stored_period) == PayrollStatus.APPROVED:
                raise payroll_locked()  # moving an input out of an approved period
        self._check_company()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        stored_period = type(self)._base_manager.filter(pk=self.pk).values_list("period_id", flat=True).first()
        if self._period_status(stored_period or self.period_id) == PayrollStatus.APPROVED:
            raise payroll_locked()
        return super().delete(*args, **kwargs)
