import django_filters

from .models import Offboarding, OffboardingReason, OffboardingStatus


class OffboardingFilter(django_filters.FilterSet):
    status = django_filters.MultipleChoiceFilter(choices=OffboardingStatus.choices)
    reason = django_filters.ChoiceFilter(choices=OffboardingReason.choices)
    employee = django_filters.NumberFilter(field_name="employee_id")
    department = django_filters.NumberFilter(field_name="employee__department_id")
    last_day_from = django_filters.DateFilter(field_name="last_day", lookup_expr="gte")
    last_day_to = django_filters.DateFilter(field_name="last_day", lookup_expr="lte")

    class Meta:
        model = Offboarding
        fields = ["status", "reason", "employee", "department", "last_day_from", "last_day_to"]
