"""FK filters are plain numbers on purpose: a ModelChoiceFilter would validate the id against
all companies and answer 400 vs empty, leaking whether another tenant's id exists (BR-37)."""

import django_filters

from .models import (
    Application,
    ApplicationStatus,
    Interview,
    InterviewStatus,
    Job,
    JobStatus,
    Offer,
    OfferStatus,
)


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
    # Business date (Africa/Nairobi), inclusive — D-23.
    created_from = django_filters.DateFilter(field_name="created_at", lookup_expr="date__gte")

    class Meta:
        model = Application
        fields = ["status", "job", "created_from"]


class PublicJobFilter(django_filters.FilterSet):
    department = django_filters.NumberFilter(field_name="department_id")

    class Meta:
        model = Job
        fields = ["department"]


class InterviewFilter(django_filters.FilterSet):
    """date_from / date_to are business dates (Africa/Nairobi), inclusive."""

    date_from = django_filters.DateFilter(field_name="scheduled_at", lookup_expr="date__gte")
    date_to = django_filters.DateFilter(field_name="scheduled_at", lookup_expr="date__lte")
    interviewer = django_filters.NumberFilter(field_name="interviewer_id")
    status = django_filters.MultipleChoiceFilter(choices=InterviewStatus.choices)
    application = django_filters.NumberFilter(field_name="application_id")
    job = django_filters.NumberFilter(field_name="application__job_id")

    class Meta:
        model = Interview
        fields = ["date_from", "date_to", "interviewer", "status", "application", "job"]


class OfferFilter(django_filters.FilterSet):
    status = django_filters.MultipleChoiceFilter(choices=OfferStatus.choices)
    application = django_filters.NumberFilter(field_name="application_id")
    job = django_filters.NumberFilter(field_name="application__job_id")

    class Meta:
        model = Offer
        fields = ["status", "application", "job"]
