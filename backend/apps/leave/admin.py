from django.contrib import admin

from .models import LeaveBalance, LeaveLedger, LeaveRequest, LeaveType, PublicHoliday


@admin.register(PublicHoliday)
class PublicHolidayAdmin(admin.ModelAdmin):
    list_display = ("date", "name", "company")
    list_filter = ("company",)


@admin.register(LeaveType)
class LeaveTypeAdmin(admin.ModelAdmin):
    list_display = ("name", "company", "annual_days", "is_paid", "requires_balance")
    list_filter = ("company",)


@admin.register(LeaveBalance)
class LeaveBalanceAdmin(admin.ModelAdmin):
    """Read-only: balances change only through requests and grants (BR-22 ledger)."""

    list_display = ("employee", "leave_type", "year", "entitled", "used", "pending")
    list_filter = ("company", "year", "leave_type")
    list_select_related = ("employee__user", "leave_type")

    def has_change_permission(self, request, obj=None):
        return False

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(LeaveLedger)
class LeaveLedgerAdmin(LeaveBalanceAdmin):
    list_display = ("created_at", "balance", "kind", "days", "request", "actor")
    list_filter = ("company", "kind")
    list_select_related = ("balance__employee__user", "balance__leave_type", "actor")


@admin.register(LeaveRequest)
class LeaveRequestAdmin(admin.ModelAdmin):
    list_display = ("employee", "leave_type", "start_date", "end_date", "days", "status")
    list_filter = ("company", "status", "leave_type")
    list_select_related = ("employee__user", "leave_type")
    readonly_fields = [f.name for f in LeaveRequest._meta.fields]

    def has_add_permission(self, request):
        return False
