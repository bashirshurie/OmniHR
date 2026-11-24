from rest_framework import serializers

from apps.core.tenancy import TenantPrimaryKeyRelatedField
from apps.employees.models import Employee

from . import services
from .models import RATING_FIELDS, Review

READ_ONLY_KEYS = ("employee", "reviewer", "status", "overall", "employee_comment", "submitted_at", "acknowledged_at")


def _rating():
    return serializers.IntegerField(min_value=1, max_value=5, required=False, allow_null=True)


class ReviewSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.user.full_name", read_only=True)
    employee_no = serializers.CharField(source="employee.employee_no", read_only=True)
    department_name = serializers.CharField(source="employee.department.name", read_only=True)
    reviewer_name = serializers.CharField(source="reviewer.full_name", read_only=True)

    class Meta:
        model = Review
        fields = [
            "id", "employee", "employee_name", "employee_no", "department_name", "reviewer", "reviewer_name",
            "period", *RATING_FIELDS, "overall", "goals", "strengths", "improvements", "status",
            "employee_comment", "submitted_at", "acknowledged_at", "created_at", "updated_at",
        ]  # fmt: skip
        read_only_fields = fields


class _ReviewInputSerializer(serializers.Serializer):
    period = serializers.CharField(max_length=7)
    quality = _rating()
    delivery = _rating()
    teamwork = _rating()
    communication = _rating()
    goals = serializers.CharField(required=False, allow_blank=True, max_length=5000)
    strengths = serializers.CharField(required=False, allow_blank=True, max_length=5000)
    improvements = serializers.CharField(required=False, allow_blank=True, max_length=5000)

    def validate_period(self, value):
        value = value.strip().upper()
        if not services.is_period(value):
            raise serializers.ValidationError("Use YYYY-H1 or YYYY-H2 (e.g. 2026-H2).")
        return value


class ReviewCreateSerializer(_ReviewInputSerializer):
    employee = TenantPrimaryKeyRelatedField(queryset=Employee.objects.select_related("manager"))


class ReviewUpdateSerializer(_ReviewInputSerializer):
    """PATCH of a draft: only period, ratings and the texts. Read-only keys in the body → 400."""

    def validate(self, attrs):
        sent = [key for key in READ_ONLY_KEYS if key in self.initial_data]
        if sent:
            raise serializers.ValidationError({key: ["This field cannot be changed here."] for key in sent})
        return attrs


class AcknowledgeSerializer(serializers.Serializer):
    comment = serializers.CharField(required=False, allow_blank=True, default="", max_length=5000)
