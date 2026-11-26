from django.utils.dateparse import parse_datetime
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.core.tenancy import TenantModelSerializer, TenantPrimaryKeyRelatedField

from . import services
from .models import (
    Application,
    ApplicationStatus,
    Candidate,
    CandidateScore,
    Interview,
    Job,
    Offer,
)

PIPELINE_SCHEMA = {
    "type": "object",
    "properties": {s: {"type": "integer"} for s in ApplicationStatus.values},
}


class JobSerializer(TenantModelSerializer):
    """Status and approval fields are read-only: they change only through actions."""

    department_name = serializers.CharField(source="department.name", read_only=True)
    hiring_manager_name = serializers.CharField(source="hiring_manager.full_name", read_only=True)
    applications_count = serializers.SerializerMethodField()
    pipeline = serializers.SerializerMethodField()

    class Meta:
        model = Job
        fields = [
            "id",
            "title",
            "description",
            "department",
            "department_name",
            "hiring_manager",
            "hiring_manager_name",
            "headcount",
            "salary_min",
            "salary_max",
            "closes_on",
            "status",
            "approved_at",
            "approved_by",
            "reject_reason",
            "applications_count",
            "pipeline",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "hiring_manager",
            "status",
            "approved_at",
            "approved_by",
            "reject_reason",
            "created_at",
            "updated_at",
        ]

    def get_applications_count(self, job) -> int:
        return sum(services.pipeline_of(job).values())

    @extend_schema_field(PIPELINE_SCHEMA)
    def get_pipeline(self, job) -> dict:
        return services.pipeline_of(job)

    def validate(self, attrs):
        """BR-03 field errors, using current values for fields a PATCH leaves out."""
        current = self.instance

        def value(name):
            if name in attrs:
                return attrs[name]
            return getattr(current, name) if current else None

        errors = services.job_field_errors(
            headcount=value("headcount"),
            salary_min=value("salary_min"),
            salary_max=value("salary_max"),
            closes_on=attrs.get("closes_on"),  # only a newly sent date is checked here
        )
        if errors:
            raise serializers.ValidationError(errors)
        return super().validate(attrs)


class ReasonSerializer(serializers.Serializer):
    reason = serializers.CharField(allow_blank=True, required=False, max_length=2000)


class CandidateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Candidate
        fields = ["id", "full_name", "email", "phone"]
        read_only_fields = fields


class ApplicationJobSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source="department.name", read_only=True)

    class Meta:
        model = Job
        fields = ["id", "title", "status", "department_name"]
        read_only_fields = fields


class ApplicationSerializer(serializers.ModelSerializer):
    """Read-only view of an application in lists; the detail adds scores, interviews, offer."""

    candidate = CandidateSerializer(read_only=True)
    job = ApplicationJobSerializer(read_only=True)
    has_cv = serializers.SerializerMethodField()
    average_score = serializers.SerializerMethodField()

    class Meta:
        model = Application
        fields = [
            "id",
            "job",
            "candidate",
            "status",
            "source",
            "cover_letter",
            "rejected_reason",
            "has_cv",
            "average_score",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_has_cv(self, application) -> bool:
        return bool(application.cv_file)

    @extend_schema_field(OpenApiTypes.NUMBER)
    def get_average_score(self, application):
        """Mean of skills/experience/culture over all scorers (2 decimals), null if unscored."""
        return services.average_score(application)


class ApplicationTransitionSerializer(serializers.Serializer):
    to = serializers.ChoiceField(choices=services.MANUAL_APPLICATION_MOVES)
    reason = serializers.CharField(allow_blank=True, required=False, max_length=2000)


# --- scoring (F03) -----------------------------------------------------------------------------------


class CandidateScoreSerializer(serializers.ModelSerializer):
    """BR-07: each criterion 1–5 (out of range → 400 field error)."""

    skills = serializers.IntegerField(min_value=1, max_value=5)
    experience = serializers.IntegerField(min_value=1, max_value=5)
    culture = serializers.IntegerField(min_value=1, max_value=5)
    comment = serializers.CharField(allow_blank=True, required=False, max_length=2000, default="")
    scorer_name = serializers.CharField(source="scorer.full_name", read_only=True)
    average = serializers.SerializerMethodField()

    class Meta:
        model = CandidateScore
        fields = [
            "id",
            "application",
            "scorer",
            "scorer_name",
            "skills",
            "experience",
            "culture",
            "average",
            "comment",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "application", "scorer", "created_at", "updated_at"]

    @extend_schema_field(OpenApiTypes.NUMBER)
    def get_average(self, score):
        return services.average_of(score.skills + score.experience + score.culture, 1)


# --- interviews (F04) --------------------------------------------------------------------------------


class InterviewSerializer(TenantModelSerializer):
    """`application` is set on create only; status, feedback and rating change only through
    the complete / cancel / no_show actions."""

    interviewer = TenantPrimaryKeyRelatedField(queryset=User.objects.all())
    duration_min = serializers.IntegerField(
        min_value=1, max_value=services.MAX_INTERVIEW_MINUTES, required=False
    )
    interviewer_name = serializers.CharField(source="interviewer.full_name", read_only=True)
    candidate_name = serializers.CharField(source="application.candidate.full_name", read_only=True)
    job = serializers.IntegerField(source="application.job_id", read_only=True)
    job_title = serializers.CharField(source="application.job.title", read_only=True)

    class Meta:
        model = Interview
        fields = [
            "id",
            "application",
            "candidate_name",
            "job",
            "job_title",
            "interviewer",
            "interviewer_name",
            "scheduled_at",
            "duration_min",
            "mode",
            "location",
            "status",
            "feedback",
            "rating",
            "created_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "status",
            "feedback",
            "rating",
            "created_by",
            "created_at",
            "updated_at",
        ]

    def get_fields(self):
        fields = super().get_fields()
        if isinstance(self.instance, Interview):  # update: the application cannot change
            fields["application"].read_only = True
        return fields


class InterviewCompleteSerializer(serializers.Serializer):
    feedback = serializers.CharField(allow_blank=True, required=False, max_length=5000, default="")
    rating = serializers.IntegerField(min_value=1, max_value=5, required=False, allow_null=True)


class InterviewBriefSerializer(serializers.ModelSerializer):
    interviewer_name = serializers.CharField(source="interviewer.full_name", read_only=True)

    class Meta:
        model = Interview
        fields = [
            "id",
            "interviewer",
            "interviewer_name",
            "scheduled_at",
            "duration_min",
            "mode",
            "location",
            "status",
            "rating",
        ]
        read_only_fields = fields


# --- offers (F05) ------------------------------------------------------------------------------------


class OfferSerializer(TenantModelSerializer):
    """HR creates a draft and may change salary / start_date while draft (D-20). Status and
    dates change only through actions. `is_expired`: sent and past expires_at (D-21)."""

    salary = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)
    is_expired = serializers.SerializerMethodField()
    candidate_name = serializers.CharField(source="application.candidate.full_name", read_only=True)
    job = serializers.IntegerField(source="application.job_id", read_only=True)
    job_title = serializers.CharField(source="application.job.title", read_only=True)

    class Meta:
        model = Offer
        fields = [
            "id",
            "application",
            "candidate_name",
            "job",
            "job_title",
            "salary",
            "start_date",
            "status",
            "is_expired",
            "approved_by",
            "approved_at",
            "sent_at",
            "expires_at",
            "responded_at",
            "created_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "status",
            "approved_by",
            "approved_at",
            "sent_at",
            "expires_at",
            "responded_at",
            "created_by",
            "created_at",
            "updated_at",
        ]
        # unique(application) is a business rule (offer_not_allowed, 409) checked by the service
        # under a row lock, not DRF's 400 UniqueValidator; the DB constraint stays as a backstop.
        extra_kwargs = {"application": {"validators": []}}

    def get_fields(self):
        fields = super().get_fields()
        if isinstance(self.instance, Offer):  # update: the application cannot change
            fields["application"].read_only = True
        return fields

    def get_is_expired(self, offer) -> bool:
        return services.is_expired(offer)




class AcceptedEmployeeSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    employee_no = serializers.CharField()


class OfferAcceptResponseSerializer(OfferSerializer):
    """accept response: the offer + the employee created from it (BR-14). `temp_password` is
    present only on the first successful accept (null on an idempotent repeat, BR-11/BR-36)."""

    employee = AcceptedEmployeeSerializer(allow_null=True, read_only=True)
    temp_password = serializers.CharField(allow_null=True, read_only=True)

    class Meta(OfferSerializer.Meta):
        fields = [*OfferSerializer.Meta.fields, "employee", "temp_password"]
        read_only_fields = fields

class OfferLetterSerializer(serializers.Serializer):
    offer_id = serializers.IntegerField()
    status = serializers.CharField()
    company_name = serializers.CharField()
    candidate_name = serializers.CharField()
    candidate_email = serializers.EmailField()
    job_title = serializers.CharField()
    department = serializers.CharField()
    salary = serializers.DecimalField(max_digits=12, decimal_places=2)
    currency = serializers.CharField()
    start_date = serializers.DateField()
    sent_at = serializers.DateTimeField(allow_null=True)
    expires_at = serializers.DateTimeField(allow_null=True)


class StatusChangeSerializer(serializers.Serializer):
    """One status change of an application, read from its AuditLog entry (D-25). No IP."""

    at = serializers.DateTimeField(source="created_at")
    from_status = serializers.SerializerMethodField()
    to_status = serializers.SerializerMethodField()
    actor_name = serializers.CharField(source="actor.full_name", default=None)
    reason = serializers.SerializerMethodField()

    def get_from_status(self, entry) -> str:
        return entry.changes["status"][0]

    def get_to_status(self, entry) -> str:
        return entry.changes["status"][1]

    def get_reason(self, entry) -> str:
        return entry.changes.get("reason", "")


def _iso(value):
    """Audit entries store datetimes as str(datetime); give the client ISO 8601."""
    parsed = parse_datetime(value) if isinstance(value, str) else None
    return parsed.isoformat() if parsed else value


class InterviewChangeSerializer(serializers.Serializer):
    """One edit of an interview of this application, read from its `interview.updated` AuditLog
    entry (D-57). `scheduled_at` = [old, new] when the time moved (a reschedule), else null;
    `changed` = every changed field. No IP."""

    at = serializers.DateTimeField(source="created_at")
    interview = serializers.SerializerMethodField()
    actor_name = serializers.CharField(source="actor.full_name", default=None)
    scheduled_at = serializers.SerializerMethodField()
    changed = serializers.SerializerMethodField()

    def get_interview(self, entry) -> int:
        return int(entry.entity_id)

    @extend_schema_field(serializers.ListField(child=serializers.DateTimeField(), allow_null=True))
    def get_scheduled_at(self, entry):
        change = entry.changes.get("scheduled_at")
        return [_iso(change[0]), _iso(change[1])] if change else None

    @extend_schema_field(serializers.ListField(child=serializers.CharField()))
    def get_changed(self, entry):
        return sorted(entry.changes)


class ApplicationDetailSerializer(ApplicationSerializer):
    """Detail view: + scores, average_score, interviews, offer, status_history (D-25),
    interview_history (D-57)."""

    scores = CandidateScoreSerializer(many=True, read_only=True)
    interviews = InterviewBriefSerializer(many=True, read_only=True)
    offer = serializers.SerializerMethodField()
    status_history = serializers.SerializerMethodField()
    interview_history = serializers.SerializerMethodField()

    class Meta(ApplicationSerializer.Meta):
        fields = [
            *ApplicationSerializer.Meta.fields,
            "scores",
            "interviews",
            "offer",
            "status_history",
            "interview_history",
        ]
        read_only_fields = fields

    @extend_schema_field(InterviewChangeSerializer(many=True))
    def get_interview_history(self, application):
        """Edits / reschedules of this application's interviews, oldest first (D-57)."""
        ids = [str(pk) for pk in application.interviews.values_list("pk", flat=True)]
        entries = (
            AuditLog.objects.filter(
                company_id=application.company_id,
                entity="Interview",
                entity_id__in=ids,
                action="interview.updated",
            )
            .select_related("actor")
            .order_by("created_at", "id")
        )
        return InterviewChangeSerializer(entries, many=True).data

    @extend_schema_field(StatusChangeSerializer(many=True))
    def get_status_history(self, application):
        """Status transitions of this application, oldest first (transition() logs `status: [from, to]`)."""
        entries = (
            AuditLog.objects.filter(
                company_id=application.company_id,
                entity="Application",
                entity_id=str(application.pk),
                changes__has_key="status",
            )
            .select_related("actor")
            .order_by("created_at", "id")
        )
        return StatusChangeSerializer(entries, many=True).data

    @extend_schema_field(OfferSerializer(allow_null=True))
    def get_offer(self, application):
        offer = Offer.objects.filter(application=application).first()
        return OfferSerializer(offer, context=self.context).data if offer else None


# --- public careers ----------------------------------------------------------------------------------


class PublicJobSerializer(serializers.ModelSerializer):
    """What the public may see: no salary, hiring manager, counts or internal status."""

    department = serializers.CharField(source="department.name", read_only=True)

    class Meta:
        model = Job
        fields = ["id", "title", "description", "department", "headcount", "closes_on"]
        read_only_fields = fields


class PublicApplicationSerializer(serializers.Serializer):
    job = serializers.IntegerField(min_value=1)
    full_name = serializers.CharField(max_length=150)
    email = serializers.EmailField(max_length=254)
    phone = serializers.CharField(max_length=30, required=False, allow_blank=True, default="")
    cover_letter = serializers.CharField(
        max_length=5000, required=False, allow_blank=True, default=""
    )
    cv = serializers.FileField(help_text="PDF, at most 5 MB.")


class PublicApplicationResultSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    job = serializers.IntegerField()
    status = serializers.CharField()
