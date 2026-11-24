"""FK filters are plain numbers (see recruitment.filters): no 400-vs-empty leak of other tenants' ids."""

import django_filters

from .models import Employee, EmployeeStatus, OnboardingTask, OwnerRole


class EmployeeFilter(django_filters.FilterSet):
    status = django_filters.MultipleChoiceFilter(choices=EmployeeStatus.choices)
    department = django_filters.NumberFilter(field_name="department_id")
    manager = django_filters.NumberFilter(field_name="manager_id")

    class Meta:
        model = Employee
        fields = ["status", "department", "manager"]


class OnboardingTaskFilter(django_filters.FilterSet):
    employee = django_filters.NumberFilter(field_name="employee_id")
    owner_role = django_filters.ChoiceFilter(choices=OwnerRole.choices)
    status = django_filters.ChoiceFilter(
        choices=[("open", "Open"), ("done", "Done")], method="filter_status"
    )

    class Meta:
        model = OnboardingTask
        fields = ["employee", "owner_role", "status"]

    def filter_status(self, queryset, name, value):
        return queryset.filter(completed_at__isnull=(value == "open"))
