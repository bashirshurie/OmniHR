"""FK filters are plain numbers (see recruitment.filters): no 400-vs-empty leak of other tenants' ids."""

import django_filters
from django.db.models import Q

from apps.recruitment.services import business_today

from .models import Attendance, AttendanceStatus


class AttendanceFilter(django_filters.FilterSet):
    """`status` uses the effective status: `incomplete` includes open records of past days and
    `open` only today's (BR-24)."""

    employee = django_filters.NumberFilter(field_name="employee_id")
    date_from = django_filters.DateFilter(field_name="date", lookup_expr="gte")
    date_to = django_filters.DateFilter(field_name="date", lookup_expr="lte")
    status = django_filters.MultipleChoiceFilter(choices=AttendanceStatus.choices, method="filter_status")

    class Meta:
        model = Attendance
        fields = ["employee", "date_from", "date_to", "status"]

    def filter_status(self, queryset, name, values):
        if not values:
            return queryset
        today = business_today()
        condition = Q()
        for value in values:
            if value == AttendanceStatus.OPEN:
                condition |= Q(status=AttendanceStatus.OPEN, date__gte=today)
            elif value == AttendanceStatus.INCOMPLETE:
                condition |= Q(status=AttendanceStatus.INCOMPLETE) | Q(status=AttendanceStatus.OPEN, date__lt=today)
            else:
                condition |= Q(status=value)
        return queryset.filter(condition)
