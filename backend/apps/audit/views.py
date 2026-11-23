from rest_framework import viewsets

from apps.accounts.permissions import IsHRAdmin

from .filters import AuditLogFilter
from .models import AuditLog
from .serializers import AuditLogSerializer


class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    """Audit trail (X03, BR-36). HR Admin only, read-only."""

    serializer_class = AuditLogSerializer
    permission_classes = [IsHRAdmin]
    filterset_class = AuditLogFilter
    search_fields = ["action", "entity", "entity_id", "actor__email"]
    ordering_fields = ["created_at", "action", "entity"]
    ordering = ["-created_at", "-id"]

    def get_queryset(self):
        return AuditLog.objects.select_related("actor")
