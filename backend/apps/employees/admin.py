from django.contrib import admin

from .models import Employee, OnboardingTask


@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):
    list_display = ("employee_no", "user", "company", "department", "status", "hire_date")
    list_filter = ("company", "status")
    search_fields = ("employee_no", "user__full_name", "user__email")
    list_select_related = ("user", "company", "department")
    readonly_fields = ("employee_no", "status", "offer", "created_at", "updated_at")


@admin.register(OnboardingTask)
class OnboardingTaskAdmin(admin.ModelAdmin):
    list_display = ("title", "employee", "owner_role", "required", "due_date", "completed_at")
    list_filter = ("company", "owner_role", "required")
    list_select_related = ("employee__user",)
    readonly_fields = ("completed_at", "completed_by", "created_at", "updated_at")
