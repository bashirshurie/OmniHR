from rest_framework import viewsets

from apps.accounts.permissions import IsHRAdmin
from apps.core.tenancy import TenantScopedViewSetMixin

from .filters import AuditLogFilter
from .models import AuditLog
from .serializers import AuditLogSerializer


class AuditLogViewSet(TenantScopedViewSetMixin, viewsets.ReadOnlyModelViewSet):
    """Audit trail (X03, BR-36). HR Admin only, read-only, own company only (BR-37)."""

    queryset = AuditLog.objects.select_related("actor")
    serializer_class = AuditLogSerializer
    permission_classes = [IsHRAdmin]
    filterset_class = AuditLogFilter
    search_fields = ["action", "entity", "entity_id", "actor__email"]
    ordering_fields = ["created_at", "action", "entity"]
    ordering = ["-created_at", "-id"]
