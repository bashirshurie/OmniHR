from rest_framework import serializers

from apps.core.tenancy import TenantPrimaryKeyRelatedField
from apps.employees.models import Employee

from .models import MANAGER_ITEMS, Offboarding, OffboardingReason


class OffboardingSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.user.full_name", read_only=True)
    employee_no = serializers.CharField(source="employee.employee_no", read_only=True)
    employee_status = serializers.CharField(source="employee.status", read_only=True)
    department_name = serializers.CharField(source="employee.department.name", read_only=True)
    job_title = serializers.CharField(source="employee.job_title", read_only=True)
    initiated_by_name = serializers.CharField(source="initiated_by.full_name", read_only=True)
    completed_by_name = serializers.CharField(
        source="completed_by.full_name", read_only=True, allow_null=True, default=None
    )
    open_items = serializers.ListField(child=serializers.CharField(), read_only=True)
    manager_items = serializers.SerializerMethodField()

    class Meta:
        model = Offboarding
        fields = [
            "id", "employee", "employee_name", "employee_no", "employee_status", "department_name", "job_title",
            "last_day", "reason", "notes", "checklist", "open_items", "manager_items", "status",
            "initiated_by", "initiated_by_name", "completed_by", "completed_by_name", "completed_at",
            "created_at", "updated_at",
        ]  # fmt: skip
        read_only_fields = fields

    def get_manager_items(self, obj) -> list[str]:
        """Checklist keys a Hiring Manager may tick (D-48)."""
        return sorted(MANAGER_ITEMS)


class OffboardingCreateSerializer(serializers.Serializer):
    employee = TenantPrimaryKeyRelatedField(queryset=Employee.objects.select_related("manager"))
    last_day = serializers.DateField()
    reason = serializers.ChoiceField(choices=OffboardingReason.choices)
    notes = serializers.CharField(required=False, allow_blank=True, default="", max_length=2000)
