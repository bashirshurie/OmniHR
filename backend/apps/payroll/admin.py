from django.contrib import admin

from .models import PayrollInput, PayrollPeriod


@admin.register(PayrollPeriod)
class PayrollPeriodAdmin(admin.ModelAdmin):
    """Read-only: payroll changes go through the audited API workflow. Approved periods are also
    locked by the model, the QuerySet and a PostgreSQL trigger (BR-29)."""

    list_display = ("month", "company", "status", "prepared_by", "approved_by", "approved_at")
    list_filter = ("company", "status")
    readonly_fields = [f.name for f in PayrollPeriod._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PayrollInput)
class PayrollInputAdmin(admin.ModelAdmin):
    list_display = ("period", "employee_no", "employee_name", "gross", "tax", "net")
    list_filter = ("company", "period__status")
    list_select_related = ("period",)
    readonly_fields = [f.name for f in PayrollInput._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
