from rest_framework import serializers

from apps.core.tenancy import TenantModelSerializer, TenantPrimaryKeyRelatedField
from apps.employees.models import Employee

from . import services
from .models import LeaveBalance, LeaveLedger, LeaveRequest, LeaveType, PublicHoliday


def _viewer(serializer):
    request = serializer.context.get("request")
    return getattr(request, "user", None)


class PublicHolidaySerializer(TenantModelSerializer):
    class Meta:
        model = PublicHoliday
        fields = ["id", "date", "name", "created_at", "updated_at"]
        read_only_fields = ["created_at", "updated_at"]


class LeaveTypeSerializer(TenantModelSerializer):
    class Meta:
        model = LeaveType
        fields = ["id", "name", "annual_days", "is_paid", "requires_balance", "created_at", "updated_at"]
        read_only_fields = ["created_at", "updated_at"]

    def validate_annual_days(self, value):
        if value < 0 or value > 365:
            raise serializers.ValidationError("Must be between 0 and 365.")
        if value * 2 != int(value * 2):
            raise serializers.ValidationError("Use whole or half days.")
        return value


class LeaveBalanceSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.user.full_name", read_only=True)
    leave_type_name = serializers.CharField(source="leave_type.name", read_only=True)
    available = serializers.DecimalField(max_digits=5, decimal_places=1, read_only=True)

    class Meta:
        model = LeaveBalance
        fields = [
            "id", "employee", "employee_name", "leave_type", "leave_type_name", "year",
            "entitled", "used", "pending", "available", "updated_at",
        ]  # fmt: skip
        read_only_fields = fields


class LeaveLedgerSerializer(serializers.ModelSerializer):
    employee = serializers.IntegerField(source="balance.employee_id", read_only=True)
    leave_type = serializers.IntegerField(source="balance.leave_type_id", read_only=True)
    leave_type_name = serializers.CharField(source="balance.leave_type.name", read_only=True)
    year = serializers.IntegerField(source="balance.year", read_only=True)
    actor_name = serializers.CharField(source="actor.full_name", read_only=True, allow_null=True, default=None)

    class Meta:
        model = LeaveLedger
        fields = [
            "id", "balance", "employee", "leave_type", "leave_type_name", "year", "request",
            "kind", "days", "note", "actor", "actor_name", "created_at",
        ]  # fmt: skip
        read_only_fields = fields


class LeaveRequestSerializer(serializers.ModelSerializer):
    """Read shape. `can_decide` / `can_cancel` tell the UI which buttons to show for the viewer."""

    employee_name = serializers.CharField(source="employee.user.full_name", read_only=True)
    employee_no = serializers.CharField(source="employee.employee_no", read_only=True)
    leave_type_name = serializers.CharField(source="leave_type.name", read_only=True)
    is_paid = serializers.BooleanField(source="leave_type.is_paid", read_only=True)
    decided_by_name = serializers.CharField(
        source="decided_by.full_name", read_only=True, allow_null=True, default=None
    )
    can_decide = serializers.SerializerMethodField()
    can_cancel = serializers.SerializerMethodField()

    class Meta:
        model = LeaveRequest
        fields = [
            "id", "employee", "employee_name", "employee_no", "leave_type", "leave_type_name", "is_paid",
            "start_date", "end_date", "days", "reason", "status", "decision_note", "decided_by",
            "decided_by_name", "can_decide", "can_cancel", "created_at", "updated_at",
        ]  # fmt: skip
        read_only_fields = fields

    def get_can_decide(self, obj) -> bool:
        user = _viewer(self)
        return bool(user) and obj.status == "pending" and services.can_decide(user, obj)

    def get_can_cancel(self, obj) -> bool:
        user = _viewer(self)
        if not user or not services.can_cancel(user, obj):
            return False
        if obj.status == "pending":
            return True
        return obj.status == "approved" and obj.start_date > services.business_today()


class LeaveRequestCreateSerializer(serializers.Serializer):
    """`employee` is optional (default: the caller); only HR may name someone else. `days` is never
    accepted — the server counts it (BR-17)."""

    employee = TenantPrimaryKeyRelatedField(queryset=Employee.objects.all(), required=False)
    leave_type = TenantPrimaryKeyRelatedField(queryset=LeaveType.objects.all())
    start_date = serializers.DateField()
    end_date = serializers.DateField()
    reason = serializers.CharField(required=False, allow_blank=True, max_length=2000, default="")


class LeaveDecisionSerializer(serializers.Serializer):
    decision_note = serializers.CharField(required=False, allow_blank=True, max_length=2000, default="")


class LeavePreviewQuerySerializer(serializers.Serializer):
    leave_type = TenantPrimaryKeyRelatedField(queryset=LeaveType.objects.all())
    start_date = serializers.DateField()
    end_date = serializers.DateField()
    employee = serializers.IntegerField(required=False)


class LeavePreviewYearSerializer(serializers.Serializer):
    year = serializers.IntegerField()
    working_days = serializers.IntegerField()
    available = serializers.DecimalField(max_digits=5, decimal_places=1, allow_null=True)
    enough = serializers.BooleanField()


class LeavePreviewSerializer(serializers.Serializer):
    """Totals plus the per-calendar-year breakdown (D-54): each year's part is checked against that
    year's balance; `enough` is true only when every year covers its part."""

    working_days = serializers.IntegerField()
    available = serializers.DecimalField(max_digits=5, decimal_places=1, allow_null=True)
    enough = serializers.BooleanField()
    years = LeavePreviewYearSerializer(many=True)
