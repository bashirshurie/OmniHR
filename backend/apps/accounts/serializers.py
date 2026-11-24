from rest_framework import serializers

from apps.organization.models import Company

from .models import User


class CompanySummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        fields = ["id", "name", "slug"]
        read_only_fields = fields


class MeSerializer(serializers.ModelSerializer):
    company = CompanySummarySerializer(read_only=True, allow_null=True)
    employee_id = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "email", "full_name", "role", "must_change_password", "company", "employee_id"]
        read_only_fields = fields

    def get_employee_id(self, obj) -> int | None:
        """The user's Employee record (S2), or null (e.g. a superuser)."""
        employee = getattr(obj, "employee", None)  # reverse 1:1; missing → None
        return employee.pk if employee is not None else None


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(trim_whitespace=False, style={"input_type": "password"})


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(
        trim_whitespace=False, style={"input_type": "password"}
    )
    new_password = serializers.CharField(trim_whitespace=False, style={"input_type": "password"})


class AuthTokenResponseSerializer(serializers.Serializer):
    """Body of login / refresh / change-password. The refresh token is only in the cookie."""

    access = serializers.CharField()
    user = MeSerializer()


class CsrfResponseSerializer(serializers.Serializer):
    csrf_token = serializers.CharField()


class UserLookupSerializer(serializers.ModelSerializer):
    """Minimal user data for pickers (interviewer, filters) — D-23."""

    class Meta:
        model = User
        fields = ["id", "full_name", "role"]
        read_only_fields = fields
