import django_filters

from .models import Role, User


class UserLookupFilter(django_filters.FilterSet):
    role = django_filters.MultipleChoiceFilter(choices=Role.choices)

    class Meta:
        model = User
        fields = ["role"]
