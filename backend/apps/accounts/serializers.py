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

    class Meta:
        model = User
        fields = ["id", "email", "full_name", "role", "must_change_password", "company"]
        read_only_fields = fields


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
