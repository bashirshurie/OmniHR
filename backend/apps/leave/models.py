"""Leave (F08; BR-17…BR-22, D-05, D-33…D-35, D-38).

Day counts are Decimal(5,1): entitlements are prorated to the nearest 0.5 day (SPEC §6)."""

from django.conf import settings
from django.db import models
from django.db.models import F, Q

from apps.core.models import TenantModel

DAYS = {"max_digits": 5, "decimal_places": 1}


class PublicHoliday(TenantModel):
    """A company's public holiday: never a working day (BR-17)."""

    date = models.DateField()
    name = models.CharField(max_length=120)

    class Meta:
        ordering = ["date"]
        constraints = [
            models.UniqueConstraint(fields=["company", "date"], name="holiday_company_date_uq"),
        ]

    def __str__(self):
        return f"{self.date} {self.name}"


class LeaveType(TenantModel):
    """`requires_balance=False` (Unpaid): no LeaveBalance, no balance check; `is_paid=False` makes
    approved days an unpaid deduction in payroll (SPEC §6)."""

    name = models.CharField(max_length=60)
    annual_days = models.DecimalField(default=0, **DAYS)
    is_paid = models.BooleanField(default=True)
    requires_balance = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["company", "name"], name="leavetype_company_name_uq"),
            models.CheckConstraint(condition=Q(annual_days__gte=0), name="leavetype_annual_days_gte_0"),
        ]

    def __str__(self):
        return self.name


class LeaveBalance(TenantModel):
    """available = entitled − used − pending (BR-19). The DB checks are the last line of defence:
    the balance can never go below 0 whatever path writes it."""

    employee = models.ForeignKey("employees.Employee", on_delete=models.PROTECT, related_name="leave_balances")
    leave_type = models.ForeignKey(LeaveType, on_delete=models.PROTECT, related_name="balances")
    year = models.PositiveSmallIntegerField()
    entitled = models.DecimalField(default=0, **DAYS)
    used = models.DecimalField(default=0, **DAYS)
    pending = models.DecimalField(default=0, **DAYS)

    class Meta:
        ordering = ["employee_id", "year", "leave_type__name"]
        constraints = [
            models.UniqueConstraint(fields=["employee", "leave_type", "year"], name="leavebalance_emp_type_year_uq"),
            models.CheckConstraint(
                condition=Q(entitled__gte=0) & Q(used__gte=0) & Q(pending__gte=0),
                name="leavebalance_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(used__lte=F("entitled") - F("pending")), name="leavebalance_within_entitled"
            ),
        ]  # fmt: skip

    def __str__(self):
        return f"{self.employee_id} {self.leave_type_id} {self.year}"

    @property
    def available(self):
        return self.entitled - self.used - self.pending


class LedgerKind(models.TextChoices):
    GRANT = "grant", "Grant"
    RESERVE = "reserve", "Reserve"
    RELEASE = "release", "Release"
    DEDUCT = "deduct", "Deduct"
    RESTORE = "restore", "Restore"
    ADJUST = "adjust", "Adjust"


class AppendOnlyError(Exception):
    """LeaveLedger rows are never updated or deleted (BR-22)."""


class LeaveLedger(TenantModel):
    """Append-only history of every balance change (BR-22). `days` is always positive; `kind`
    says what it did: grant/restore/release give days back, reserve/deduct take them."""

    balance = models.ForeignKey(LeaveBalance, on_delete=models.PROTECT, related_name="ledger")
    request = models.ForeignKey(
        "LeaveRequest", null=True, blank=True, on_delete=models.PROTECT, related_name="ledger"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    kind = models.CharField(max_length=10, choices=LedgerKind.choices)
    days = models.DecimalField(**DAYS)
    note = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [models.Index(fields=["balance"], name="leaveledger_balance_idx")]
        constraints = [models.CheckConstraint(condition=Q(days__gte=0), name="leaveledger_days_gte_0")]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise AppendOnlyError("Leave ledger entries cannot be changed.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise AppendOnlyError("Leave ledger entries cannot be deleted.")


class LeaveStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"
    CANCELLED = "cancelled", "Cancelled"


# SPEC §5. approved → cancelled only before the start date (BR-21, checked in the service).
LEAVE_TRANSITIONS = {
    LeaveStatus.PENDING: (LeaveStatus.APPROVED, LeaveStatus.REJECTED, LeaveStatus.CANCELLED),
    LeaveStatus.APPROVED: (LeaveStatus.CANCELLED,),
}

ACTIVE_LEAVE_STATUSES = (LeaveStatus.PENDING, LeaveStatus.APPROVED)


class LeaveRequest(TenantModel):
    """`days` is always computed by the server (BR-17), never taken from the client."""

    employee = models.ForeignKey("employees.Employee", on_delete=models.PROTECT, related_name="leave_requests")
    leave_type = models.ForeignKey(LeaveType, on_delete=models.PROTECT, related_name="requests")
    start_date = models.DateField()
    end_date = models.DateField()
    days = models.DecimalField(**DAYS)
    reason = models.TextField(blank=True, default="")
    status = models.CharField(max_length=10, choices=LeaveStatus.choices, default=LeaveStatus.PENDING)
    decision_note = models.TextField(blank=True, default="")
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )

    class Meta:
        ordering = ["-start_date", "-id"]
        constraints = [
            models.CheckConstraint(condition=Q(end_date__gte=F("start_date")), name="leaverequest_end_gte_start"),
            models.CheckConstraint(condition=Q(days__gt=0), name="leaverequest_days_gt_0"),
        ]
        indexes = [models.Index(fields=["employee", "status"], name="leaverequest_emp_status_idx")]

    def __str__(self):
        return f"{self.employee_id} {self.leave_type_id} {self.start_date}→{self.end_date}"
