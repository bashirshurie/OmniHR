from rest_framework import serializers

from apps.core.tenancy import TenantModelSerializer

from .models import Department


class DepartmentSerializer(TenantModelSerializer):
    head_name = serializers.CharField(source="head.full_name", read_only=True, default=None)

    class Meta:
        model = Department
        fields = ["id", "name", "head", "head_name", "created_at", "updated_at"]
        read_only_fields = ["created_at", "updated_at"]
