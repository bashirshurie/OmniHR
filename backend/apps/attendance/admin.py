from django.contrib import admin

from .models import Attendance


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    """Read-only: changes go through clock-in/out and the audited HR correction (BR-24)."""

    list_display = ("date", "employee", "status", "clock_in", "clock_out", "hours")
    list_filter = ("company", "status")
    list_select_related = ("employee__user",)
    readonly_fields = [f.name for f in Attendance._meta.fields]

    def has_add_permission(self, request):
        return False
