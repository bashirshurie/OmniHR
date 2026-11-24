from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from . import services
from .models import Attendance


class AttendanceSerializer(serializers.ModelSerializer):
    """`status` is the effective status: an open record of a past day reads `incomplete` (BR-24)."""

    employee_name = serializers.CharField(source="employee.user.full_name", read_only=True)
    employee_no = serializers.CharField(source="employee.employee_no", read_only=True)
    status = serializers.SerializerMethodField()
    overtime = serializers.SerializerMethodField()
    corrected_by_name = serializers.CharField(
        source="corrected_by.full_name", read_only=True, allow_null=True, default=None
    )

    class Meta:
        model = Attendance
        fields = [
            "id", "employee", "employee_name", "employee_no", "date", "clock_in", "clock_out", "hours",
            "overtime", "status", "correction_reason", "corrected_by", "corrected_by_name",
            "created_at", "updated_at",
        ]  # fmt: skip
        read_only_fields = fields

    def get_status(self, obj) -> str:
        return services.effective_status(obj)

    @extend_schema_field(serializers.DecimalField(max_digits=4, decimal_places=2))
    def get_overtime(self, obj):
        return str(services.record_overtime(obj))


class AttendanceCorrectSerializer(serializers.Serializer):
    clock_in = serializers.DateTimeField()
    clock_out = serializers.DateTimeField()
    reason = serializers.CharField(max_length=2000)


class TimesheetQuerySerializer(serializers.Serializer):
    employee = serializers.IntegerField(required=False)
    month = serializers.RegexField(r"^\d{4}-(0[1-9]|1[0-2])$", error_messages={"invalid": "Use YYYY-MM."})


class TimesheetDaySerializer(serializers.Serializer):
    date = serializers.DateField()
    weekday = serializers.CharField()
    working_day = serializers.BooleanField()
    status = serializers.ChoiceField(
        choices=["present", "incomplete", "on_leave", "holiday", "weekend", "absent"], allow_null=True
    )
    attendance_id = serializers.IntegerField(allow_null=True)
    attendance_status = serializers.CharField(allow_null=True)
    clock_in = serializers.DateTimeField(allow_null=True)
    clock_out = serializers.DateTimeField(allow_null=True)
    hours = serializers.DecimalField(max_digits=4, decimal_places=2, allow_null=True)
    overtime = serializers.DecimalField(max_digits=4, decimal_places=2)
    leave_type = serializers.CharField(allow_null=True)
    holiday = serializers.CharField(allow_null=True)


class TimesheetTotalsSerializer(serializers.Serializer):
    hours = serializers.DecimalField(max_digits=6, decimal_places=2)
    overtime_hours = serializers.DecimalField(max_digits=6, decimal_places=2)
    present_days = serializers.IntegerField()
    absent_days = serializers.IntegerField()
    leave_days = serializers.DictField(child=serializers.IntegerField())


class TimesheetSerializer(serializers.Serializer):
    employee = serializers.IntegerField()
    employee_name = serializers.CharField()
    month = serializers.CharField()
    days = TimesheetDaySerializer(many=True)
    totals = TimesheetTotalsSerializer()
