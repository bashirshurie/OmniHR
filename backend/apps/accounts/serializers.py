from rest_framework import serializers

from .models import User


class MeSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "email", "full_name", "role", "must_change_password"]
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
