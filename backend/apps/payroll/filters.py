"""FK filters are plain numbers (see recruitment.filters): no 400-vs-empty leak of other tenants' ids."""

import django_filters

from .models import PayrollInput, PayrollPeriod, PayrollStatus


class PayrollPeriodFilter(django_filters.FilterSet):
    status = django_filters.MultipleChoiceFilter(choices=PayrollStatus.choices)
    year = django_filters.NumberFilter(field_name="month", lookup_expr="year")

    class Meta:
        model = PayrollPeriod
        fields = ["status", "year"]


class PayrollInputFilter(django_filters.FilterSet):
    period = django_filters.NumberFilter(field_name="period_id")
    employee = django_filters.NumberFilter(field_name="employee_id")
    # Snapshot (D-42): an old period is filtered by the department the employee was in then.
    department_name = django_filters.CharFilter(field_name="department_name", lookup_expr="iexact")

    class Meta:
        model = PayrollInput
        fields = ["period", "employee", "department_name"]


class PayslipFilter(django_filters.FilterSet):
    period = django_filters.NumberFilter(field_name="period_id")
    employee = django_filters.NumberFilter(field_name="employee_id")
    year = django_filters.NumberFilter(field_name="period__month", lookup_expr="year")

    class Meta:
        model = PayrollInput
        fields = ["period", "employee", "year"]
