import re
from datetime import date
from decimal import Decimal

from django.conf import settings
from rest_framework import serializers

from .models import PayrollInput, PayrollPeriod
from .services import MANUAL_FIELDS

MONEY = {"max_digits": 12, "decimal_places": 2}


class PayrollPeriodSerializer(serializers.ModelSerializer):
    label = serializers.SerializerMethodField()
    prepared_by_name = serializers.CharField(source="prepared_by.full_name", read_only=True)
    approved_by_name = serializers.CharField(source="approved_by.full_name", read_only=True, default=None)
    is_locked = serializers.BooleanField(read_only=True)
    input_count = serializers.IntegerField(read_only=True, default=0)
    total_gross = serializers.DecimalField(**MONEY, read_only=True, default=Decimal("0.00"))
    total_net = serializers.DecimalField(**MONEY, read_only=True, default=Decimal("0.00"))
    tax_rate = serializers.SerializerMethodField(help_text="PAYROLL_TAX_RATE, e.g. \"0.05\" (D-46)")

    class Meta:
        model = PayrollPeriod
        fields = [
            "id", "month", "label", "status", "is_locked",
            "prepared_by", "prepared_by_name", "approved_by", "approved_by_name",
            "submitted_at", "approved_at", "return_note",
            "input_count", "total_gross", "total_net", "tax_rate", "created_at", "updated_at",
        ]
        read_only_fields = fields

    def get_label(self, obj) -> str:
        return f"{obj.month:%Y-%m}"

    def get_tax_rate(self, obj) -> str:
        """The server's rate, read-only, so the UI can preview tax exactly; the server still computes it."""
        return str(settings.PAYROLL_TAX_RATE)


class PayrollPeriodCreateSerializer(serializers.Serializer):
    month = serializers.CharField(help_text="YYYY-MM")

    def validate_month(self, value) -> date:
        if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", value or ""):
            raise serializers.ValidationError("Use the format YYYY-MM.")
        year, month = (int(part) for part in value.split("-"))
        return date(year, month, 1)


class PayrollReturnSerializer(serializers.Serializer):
    return_note = serializers.CharField(max_length=2000, trim_whitespace=True)


class PayrollInputSerializer(serializers.ModelSerializer):
    period_month = serializers.DateField(source="period.month", read_only=True)
    period_status = serializers.CharField(source="period.status", read_only=True)
    prorated_base = serializers.DecimalField(**MONEY, read_only=True)

    class Meta:
        model = PayrollInput
        fields = [
            "id", "period", "period_month", "period_status", "employee",
            "employee_no", "employee_name", "department_name", "job_title",
            "working_days", "days_worked", "base", "prorated_base",
            "overtime_hours", "overtime_pay", "unpaid_days", "unpaid_deduction",
            "allowances", "other_deductions", "note", "gross", "tax", "net",
            "created_at", "updated_at",
        ]
        read_only_fields = fields


class PayrollInputUpdateSerializer(serializers.Serializer):
    """PATCH body (BR-28): only the manual fields; any other key → 400 "read-only"."""

    allowances = serializers.DecimalField(**MONEY, min_value=Decimal("0"), required=False)
    other_deductions = serializers.DecimalField(**MONEY, min_value=Decimal("0"), required=False)
    note = serializers.CharField(max_length=500, allow_blank=True, required=False)

    def validate(self, attrs):
        refused = sorted(set(getattr(self, "initial_data", {}) or {}) - set(MANUAL_FIELDS))
        if refused:
            raise serializers.ValidationError({name: ["This field is read-only."] for name in refused})
        return attrs


class PayslipSerializer(serializers.ModelSerializer):
    """Print view (F10). Employee details come from the snapshot (D-42), never the live record."""

    company_name = serializers.CharField(source="company.name", read_only=True)
    period_month = serializers.DateField(source="period.month", read_only=True)
    period_label = serializers.SerializerMethodField()
    approved_at = serializers.DateTimeField(source="period.approved_at", read_only=True)
    prorated_base = serializers.DecimalField(**MONEY, read_only=True)

    class Meta:
        model = PayrollInput
        fields = [
            "id", "company_name", "period", "period_month", "period_label", "approved_at", "employee",
            "employee_no", "employee_name", "department_name", "job_title",
            "working_days", "days_worked", "base", "prorated_base",
            "overtime_hours", "overtime_pay", "allowances", "unpaid_days", "unpaid_deduction",
            "gross", "tax", "other_deductions", "net",
        ]
        read_only_fields = fields

    def get_period_label(self, obj) -> str:
        return f"{obj.period.month:%Y-%m}"
