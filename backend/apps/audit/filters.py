import django_filters

from .models import AuditLog


class AuditLogFilter(django_filters.FilterSet):
    entity = django_filters.CharFilter(field_name="entity", lookup_expr="iexact")
    entity_id = django_filters.CharFilter(field_name="entity_id")
    action = django_filters.CharFilter(field_name="action", lookup_expr="iexact")
    actor = django_filters.NumberFilter(field_name="actor_id")
    # Dates are business dates in Africa/Nairobi (TIME_ZONE); __date converts from UTC.
    date_from = django_filters.DateFilter(field_name="created_at", lookup_expr="date__gte")
    date_to = django_filters.DateFilter(field_name="created_at", lookup_expr="date__lte")

    class Meta:
        model = AuditLog
        fields = ["entity", "entity_id", "action", "actor", "date_from", "date_to"]
