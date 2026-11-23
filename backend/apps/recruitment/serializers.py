from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.core.tenancy import TenantModelSerializer

from . import services
from .models import Application, ApplicationStatus, Candidate, Job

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
    """Read-only view of an application (list + detail). Scores, interviews and offer are added
    in S1-a2."""

    candidate = CandidateSerializer(read_only=True)
    job = ApplicationJobSerializer(read_only=True)
    has_cv = serializers.SerializerMethodField()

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
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_has_cv(self, application) -> bool:
        return bool(application.cv_file)


class ApplicationTransitionSerializer(serializers.Serializer):
    to = serializers.ChoiceField(choices=services.MANUAL_APPLICATION_MOVES)
    reason = serializers.CharField(allow_blank=True, required=False, max_length=2000)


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
