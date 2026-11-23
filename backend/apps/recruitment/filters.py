"""FK filters are plain numbers on purpose: a ModelChoiceFilter would validate the id against
all companies and answer 400 vs empty, leaking whether another tenant's id exists (BR-37)."""

import django_filters

from .models import Application, ApplicationStatus, Job, JobStatus


class JobFilter(django_filters.FilterSet):
    status = django_filters.MultipleChoiceFilter(choices=JobStatus.choices)
    department = django_filters.NumberFilter(field_name="department_id")
    hiring_manager = django_filters.NumberFilter(field_name="hiring_manager_id")

    class Meta:
        model = Job
        fields = ["status", "department", "hiring_manager"]


class ApplicationFilter(django_filters.FilterSet):
    status = django_filters.MultipleChoiceFilter(choices=ApplicationStatus.choices)
    job = django_filters.NumberFilter(field_name="job_id")

    class Meta:
        model = Application
        fields = ["status", "job"]


class PublicJobFilter(django_filters.FilterSet):
    department = django_filters.NumberFilter(field_name="department_id")

    class Meta:
        model = Job
        fields = ["department"]
