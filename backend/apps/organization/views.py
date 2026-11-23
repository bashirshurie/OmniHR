from django.db.models import ProtectedError
from rest_framework import viewsets

from apps.accounts.models import Role
from apps.accounts.permissions import HasRoleOrReadOnly
from apps.core.exceptions import BusinessRuleError
from apps.core.tenancy import TenantScopedViewSetMixin

from .models import Department
from .serializers import DepartmentSerializer


class DepartmentViewSet(TenantScopedViewSetMixin, viewsets.ModelViewSet):
    """Departments of the user's company. Every role reads; HR Admin creates/edits/deletes."""

    queryset = Department.objects.select_related("head")
    serializer_class = DepartmentSerializer
    permission_classes = [HasRoleOrReadOnly(Role.HR_ADMIN)]
    search_fields = ["name"]
    ordering_fields = ["name", "created_at"]
    ordering = ["name"]
    filterset_fields = ["head"]

    def perform_destroy(self, instance):
        try:
            instance.delete()
        except ProtectedError as exc:
            raise BusinessRuleError(
                "department_in_use", "This department is used by other records and cannot be deleted."
            ) from exc
