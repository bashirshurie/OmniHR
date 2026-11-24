"""Attendance (F09; BR-23…BR-25, D-36, D-37)."""

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import TenantModel


class AttendanceStatus(models.TextChoices):
    OPEN = "open", "Open"
    COMPLETE = "complete", "Complete"
    INCOMPLETE = "incomplete", "Incomplete"
    CORRECTED = "corrected", "Corrected"


# SPEC §5: open → complete / incomplete → corrected. D-36: HR may also correct a complete day and
# re-correct a corrected one.
ATTENDANCE_TRANSITIONS = {
    AttendanceStatus.OPEN: (AttendanceStatus.COMPLETE, AttendanceStatus.INCOMPLETE),
    AttendanceStatus.INCOMPLETE: (AttendanceStatus.CORRECTED,),
    AttendanceStatus.COMPLETE: (AttendanceStatus.CORRECTED,),
    AttendanceStatus.CORRECTED: (AttendanceStatus.CORRECTED,),
}

# Days with real hours: they count for overtime (SPEC §6, D-36).
WORKED_STATUSES = (AttendanceStatus.COMPLETE, AttendanceStatus.CORRECTED)


class Attendance(TenantModel):
    """One record per employee per business date (Africa/Nairobi, BR-23). Times are stored in UTC."""

    employee = models.ForeignKey("employees.Employee", on_delete=models.PROTECT, related_name="attendance")
    date = models.DateField()
    clock_in = models.DateTimeField()
    clock_out = models.DateTimeField(null=True, blank=True)
    hours = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True)
    status = models.CharField(max_length=12, choices=AttendanceStatus.choices, default=AttendanceStatus.OPEN)
    correction_reason = models.TextField(blank=True, default="")
    corrected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )

    class Meta:
        ordering = ["-date", "employee_id"]
        constraints = [
            models.UniqueConstraint(fields=["employee", "date"], name="attendance_employee_date_uq"),
            models.CheckConstraint(
                condition=Q(clock_out__isnull=True) | Q(clock_out__gt=models.F("clock_in")),
                name="attendance_out_after_in",
            ),
            models.CheckConstraint(
                condition=Q(hours__isnull=True) | (Q(hours__gte=0) & Q(hours__lte=16)),
                name="attendance_hours_0_16",
            ),
        ]

    def __str__(self):
        return f"{self.employee_id} {self.date} {self.status}"
