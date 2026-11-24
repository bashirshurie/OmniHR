import django_filters

from .models import Review, ReviewStatus


class ReviewFilter(django_filters.FilterSet):
    status = django_filters.MultipleChoiceFilter(choices=ReviewStatus.choices)
    period = django_filters.CharFilter(field_name="period", lookup_expr="iexact")
    employee = django_filters.NumberFilter(field_name="employee_id")
    reviewer = django_filters.NumberFilter(field_name="reviewer_id")
    department = django_filters.NumberFilter(field_name="employee__department_id")
    mine = django_filters.BooleanFilter(method="filter_mine", label="Only reviews of yourself")

    class Meta:
        model = Review
        fields = ["status", "period", "employee", "reviewer", "department", "mine"]

    def filter_mine(self, queryset, name, value):
        user = self.request.user
        return queryset.filter(employee__user=user) if value else queryset.exclude(employee__user=user)
