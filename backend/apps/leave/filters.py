"""FK filters are plain numbers (see recruitment.filters): no 400-vs-empty leak of other tenants' ids."""

import django_filters

from .models import LedgerKind, LeaveBalance, LeaveLedger, LeaveRequest, LeaveStatus, PublicHoliday


class PublicHolidayFilter(django_filters.FilterSet):
    year = django_filters.NumberFilter(field_name="date", lookup_expr="year")
    date_from = django_filters.DateFilter(field_name="date", lookup_expr="gte")
    date_to = django_filters.DateFilter(field_name="date", lookup_expr="lte")

    class Meta:
        model = PublicHoliday
        fields = ["year", "date_from", "date_to"]


class LeaveBalanceFilter(django_filters.FilterSet):
    employee = django_filters.NumberFilter(field_name="employee_id")
    leave_type = django_filters.NumberFilter(field_name="leave_type_id")
    year = django_filters.NumberFilter()

    class Meta:
        model = LeaveBalance
        fields = ["employee", "leave_type", "year"]


class LeaveLedgerFilter(django_filters.FilterSet):
    balance = django_filters.NumberFilter(field_name="balance_id")
    employee = django_filters.NumberFilter(field_name="balance__employee_id")
    request = django_filters.NumberFilter(field_name="request_id")
    kind = django_filters.MultipleChoiceFilter(choices=LedgerKind.choices)

    class Meta:
        model = LeaveLedger
        fields = ["balance", "employee", "request", "kind"]


class LeaveRequestFilter(django_filters.FilterSet):
    """date_from / date_to select requests overlapping that range (inclusive). `exclude_self=true`
    leaves out the caller's own requests (approvals queue, D-39)."""

    status = django_filters.MultipleChoiceFilter(choices=LeaveStatus.choices)
    employee = django_filters.NumberFilter(field_name="employee_id")
    leave_type = django_filters.NumberFilter(field_name="leave_type_id")
    date_from = django_filters.DateFilter(field_name="end_date", lookup_expr="gte")
    date_to = django_filters.DateFilter(field_name="start_date", lookup_expr="lte")
    exclude_self = django_filters.BooleanFilter(method="filter_exclude_self")

    class Meta:
        model = LeaveRequest
        fields = ["status", "employee", "leave_type", "date_from", "date_to", "exclude_self"]

    def filter_exclude_self(self, queryset, name, value):
        user = getattr(self.request, "user", None)
        if not value or user is None:
            return queryset
        return queryset.exclude(employee__user_id=user.pk)
