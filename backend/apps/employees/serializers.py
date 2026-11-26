from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.accounts.models import Role
from apps.core.tenancy import TenantModelSerializer, TenantPrimaryKeyRelatedField
from apps.organization.models import Department

from . import services
from .models import Employee, OnboardingTask


def _viewer(serializer):
    request = serializer.context.get("request")
    return getattr(request, "user", None)


class OnboardingProgressSerializer(serializers.Serializer):
    done = serializers.IntegerField()
    total = serializers.IntegerField()
    required_done = serializers.IntegerField()
    required_total = serializers.IntegerField()


class HiringLinkSerializer(serializers.Serializer):
    """Traceability: the offer this employee was hired from (SPEC §5 joins)."""

    offer = serializers.IntegerField()
    application = serializers.IntegerField()
    job = serializers.IntegerField()


class EmployeeSerializer(serializers.ModelSerializer):
    """Read shape. `base_salary` is null for a Hiring Manager looking at a team member (D-28);
    `hiring` is only filled for HR and HM."""

    full_name = serializers.CharField(source="user.full_name", read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)
    role = serializers.CharField(source="user.role", read_only=True)
    department_name = serializers.CharField(source="department.name", read_only=True)
    manager_name = serializers.CharField(
        source="manager.user.full_name", read_only=True, allow_null=True, default=None
    )
    base_salary = serializers.SerializerMethodField()
    onboarding = serializers.SerializerMethodField()
    hiring = serializers.SerializerMethodField()

    class Meta:
        model = Employee
        fields = [
            "id",
            "employee_no",
            "user",
            "full_name",
            "email",
            "role",
            "department",
            "department_name",
            "manager",
            "manager_name",
            "job_title",
            "hire_date",
            "base_salary",
            "status",
            "phone",
            "address",
            "onboarding",
            "hiring",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    @staticmethod
    def _is_hm_on_other(viewer, obj) -> bool:
        return viewer is not None and viewer.role == Role.HIRING_MANAGER and obj.user_id != viewer.pk

    @extend_schema_field({"type": "string", "format": "decimal", "nullable": True})
    def get_base_salary(self, obj):
        if self._is_hm_on_other(_viewer(self), obj):
            return None
        return serializers.DecimalField(max_digits=12, decimal_places=2).to_representation(
            obj.base_salary
        )

    @extend_schema_field(OnboardingProgressSerializer)
    def get_onboarding(self, obj):
        return services.onboarding_progress(obj)

    @extend_schema_field(HiringLinkSerializer(allow_null=True))
    def get_hiring(self, obj):
        viewer = _viewer(self)
        if obj.offer_id is None or viewer is None:
            return None
        if viewer.role not in (Role.HR_ADMIN, Role.HIRING_MANAGER):
            return None
        offer = obj.offer
        return {
            "offer": offer.pk,
            "application": offer.application_id,
            "job": offer.application.job_id,
        }


class EmployeeCreateSerializer(serializers.Serializer):
    """HR creates an employee directly (POST employees/). FK ids are tenant-scoped (T-40)."""

    full_name = serializers.CharField(max_length=150)
    email = serializers.EmailField(max_length=254)
    role = serializers.ChoiceField(choices=Role.choices, default=Role.EMPLOYEE)
    department = TenantPrimaryKeyRelatedField(queryset=Department.objects.all())
    manager = TenantPrimaryKeyRelatedField(
        queryset=Employee.objects.all(), allow_null=True, required=False, default=None
    )
    job_title = serializers.CharField(max_length=150)
    hire_date = serializers.DateField()
    base_salary = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)
    phone = serializers.CharField(max_length=30, allow_blank=True, required=False, default="")
    address = serializers.CharField(max_length=255, allow_blank=True, required=False, default="")


class EmployeeCreatedSerializer(EmployeeSerializer):
    """Create response: the employee plus the temporary password, shown ONCE (A-05, BR-36).
    Null when an existing user was linked (D-30)."""

    temp_password = serializers.CharField(allow_null=True, read_only=True)

    class Meta(EmployeeSerializer.Meta):
        fields = [*EmployeeSerializer.Meta.fields, "temp_password"]
        read_only_fields = fields


class EmployeeUpdateSerializer(TenantModelSerializer):
    """PATCH employees/{id}/. The allowed set depends on who asks (D-29, D-32); any other field
    in the body — employee_no, status, base_salary from a non-HR user… — is a 400 field error."""

    base_salary = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)

    class Meta:
        model = Employee
        fields = list(services.HR_EDITABLE_FIELDS)

    def validate(self, attrs):
        allowed = set(services.editable_fields_for(_viewer(self), self.instance))
        sent = set(getattr(self, "initial_data", {}) or {})
        refused = sorted(sent - allowed)
        if refused:
            raise serializers.ValidationError(
                {name: ["You cannot change this field."] for name in refused}
            )
        return super().validate(attrs)


class OnboardingTaskSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.user.full_name", read_only=True)
    employee_no = serializers.CharField(source="employee.employee_no", read_only=True)
    employee_status = serializers.CharField(source="employee.status", read_only=True)
    completed_by_name = serializers.CharField(
        source="completed_by.full_name", read_only=True, allow_null=True, default=None
    )
    is_done = serializers.BooleanField(read_only=True)
    can_complete = serializers.SerializerMethodField()
    can_reopen = serializers.SerializerMethodField()

    class Meta:
        model = OnboardingTask
        fields = [
            "id",
            "employee",
            "employee_name",
            "employee_no",
            "employee_status",
            "title",
            "owner_role",
            "required",
            "due_date",
            "is_done",
            "completed_at",
            "completed_by",
            "completed_by_name",
            "can_complete",
            "can_reopen",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_can_complete(self, obj) -> bool:
        viewer = _viewer(self)
        return viewer is not None and not obj.is_done and services.can_complete(viewer, obj)

    def get_can_reopen(self, obj) -> bool:
        viewer = _viewer(self)
        return viewer is not None and services.can_reopen(viewer, obj)


class OnboardingTaskReopenSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=500, allow_blank=True, trim_whitespace=True)
