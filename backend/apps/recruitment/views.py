from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role
from apps.accounts.permissions import IsHiringManager, IsHRAdmin, IsHROrHiringManager
from apps.audit.services import log_action
from apps.core.tenancy import TenantScopedViewSetMixin
from apps.core.utils import client_ip
from apps.organization.models import Company

from . import services
from .filters import ApplicationFilter, JobFilter, PublicJobFilter
from .models import Application, Job
from .serializers import (
    ApplicationSerializer,
    ApplicationTransitionSerializer,
    JobSerializer,
    PublicApplicationResultSerializer,
    PublicApplicationSerializer,
    PublicJobSerializer,
    ReasonSerializer,
)
from .throttles import PublicApplyRateThrottle

PUBLIC_EXEMPT = "public: scoped by company slug"


def _is_hiring_manager(user) -> bool:
    return user.role == Role.HIRING_MANAGER


# --- jobs (F01) --------------------------------------------------------------------------------------


@extend_schema(tags=["jobs"])
class JobViewSet(TenantScopedViewSetMixin, viewsets.ModelViewSet):
    """Jobs of the user's company. HR: all jobs + approve/reject/close. Hiring Manager: only jobs
    where they are the hiring manager (others → 404, BR-33); create, edit/delete while draft,
    submit, revise."""

    queryset = Job.objects.select_related("department", "hiring_manager")
    serializer_class = JobSerializer
    filterset_class = JobFilter
    search_fields = ["title"]
    ordering_fields = ["created_at", "closes_on", "title", "status"]
    ordering = ["-created_at", "-id"]

    HM_ACTIONS = {"create", "update", "partial_update", "destroy", "submit", "revise"}
    HR_ACTIONS = {"approve", "reject", "close"}

    def get_permissions(self):
        if self.action in self.HM_ACTIONS:
            return [IsHiringManager()]
        if self.action in self.HR_ACTIONS:
            return [IsHRAdmin()]
        return [IsHROrHiringManager()]

    def get_queryset(self):
        queryset = services.with_pipeline(super().get_queryset())
        if _is_hiring_manager(self.request.user):
            queryset = queryset.filter(hiring_manager=self.request.user)
        return queryset

    def perform_create(self, serializer):
        serializer.instance = services.create_job(
            company=self.company,
            actor=self.request.user,
            data=serializer.validated_data,
            ip=client_ip(self.request),
        )

    def perform_update(self, serializer):
        serializer.instance = services.update_job(
            job=serializer.instance,
            actor=self.request.user,
            data=serializer.validated_data,
            ip=client_ip(self.request),
        )

    def perform_destroy(self, instance):
        services.delete_job(job=instance, actor=self.request.user, ip=client_ip(self.request))

    def _respond(self, job):
        fresh = self.get_queryset().get(pk=job.pk)
        return Response(self.get_serializer(fresh).data)

    @extend_schema(request=None, responses=JobSerializer)
    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        """Owner HM: draft → pending_approval."""
        job = services.submit_job(job=self.get_object(), actor=request.user, ip=client_ip(request))
        return self._respond(job)

    @extend_schema(request=None, responses=JobSerializer)
    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        """HR: pending_approval → open."""
        job = services.approve_job(job=self.get_object(), actor=request.user, ip=client_ip(request))
        return self._respond(job)

    @extend_schema(request=ReasonSerializer, responses=JobSerializer)
    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        """HR: pending_approval → rejected (reason required)."""
        body = ReasonSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        job = services.reject_job(
            job=self.get_object(),
            actor=request.user,
            reason=body.validated_data.get("reason", ""),
            ip=client_ip(request),
        )
        return self._respond(job)

    @extend_schema(request=None, responses=JobSerializer)
    @action(detail=True, methods=["post"])
    def revise(self, request, pk=None):
        """Owner HM: rejected → draft."""
        job = services.revise_job(job=self.get_object(), actor=request.user, ip=client_ip(request))
        return self._respond(job)

    @extend_schema(request=None, responses=JobSerializer)
    @action(detail=True, methods=["post"])
    def close(self, request, pk=None):
        """HR: open → closed."""
        job = services.close_job(job=self.get_object(), actor=request.user, ip=client_ip(request))
        return self._respond(job)


# --- applications (F02) ------------------------------------------------------------------------------


@extend_schema(tags=["applications"])
class ApplicationViewSet(TenantScopedViewSetMixin, viewsets.ReadOnlyModelViewSet):
    """Applications of the user's company. HR: all; Hiring Manager: applications to own jobs
    (others → 404). Created only through the public careers endpoint."""

    queryset = Application.objects.select_related("job__department", "candidate")
    serializer_class = ApplicationSerializer
    permission_classes = [IsHROrHiringManager]
    filterset_class = ApplicationFilter
    search_fields = ["candidate__full_name", "candidate__email"]
    ordering_fields = ["created_at", "status"]
    ordering = ["-created_at", "-id"]

    def get_queryset(self):
        queryset = super().get_queryset()
        if _is_hiring_manager(self.request.user):
            queryset = queryset.filter(job__hiring_manager=self.request.user)
        return queryset

    @extend_schema(request=ApplicationTransitionSerializer, responses=ApplicationSerializer)
    @action(detail=True, methods=["post"])
    def transition(self, request, pk=None):
        """applied → screening, or → rejected (reason required) / withdrawn."""
        body = ApplicationTransitionSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        application = services.move_application(
            application=self.get_object(),
            to=body.validated_data["to"],
            reason=body.validated_data.get("reason", ""),
            actor=request.user,
            ip=client_ip(request),
        )
        return Response(self.get_serializer(application).data)

    @extend_schema(
        responses={(200, "application/pdf"): OpenApiTypes.BINARY, 404: OpenApiResponse(description="not_found")}
    )
    @action(detail=True, methods=["get"])
    def cv(self, request, pk=None):
        """Download the CV sent with this application (authorised users only, BR-06)."""
        application = self.get_object()
        if not application.cv_file:
            raise Http404
        filename = f"cv-application-{application.pk}.pdf"
        if settings.USE_X_ACCEL:
            response = HttpResponse(content_type="application/pdf")
            response["X-Accel-Redirect"] = f"{settings.X_ACCEL_PREFIX}{application.cv_file.name}"
            response["Content-Disposition"] = f'attachment; filename="{filename}"'
        else:
            try:
                handle = application.cv_file.open("rb")
            except FileNotFoundError as exc:
                raise Http404 from exc
            response = FileResponse(
                handle, as_attachment=True, filename=filename, content_type="application/pdf"
            )
        log_action(
            actor=request.user,
            action="application.cv_downloaded",
            entity="Application",
            entity_id=application.pk,
            ip=client_ip(request),
        )
        return response


# --- public careers (F02, no auth) -------------------------------------------------------------------


def public_company(slug: str) -> Company:
    """Unknown or inactive company → 404."""
    return get_object_or_404(Company, slug=slug, is_active=True)


@extend_schema(tags=["public"])
class PublicJobViewSet(viewsets.ReadOnlyModelViewSet):
    """GET public/companies/{slug}/jobs/ — open jobs of that company only (BR-01)."""

    tenant_exempt = PUBLIC_EXEMPT
    authentication_classes: list = []
    permission_classes = [AllowAny]
    serializer_class = PublicJobSerializer
    filterset_class = PublicJobFilter
    search_fields = ["title"]
    ordering_fields = ["closes_on", "title", "created_at"]
    ordering = ["closes_on", "id"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):  # OpenAPI generation, no slug
            return Job.objects.none()
        return services.public_open_jobs(public_company(self.kwargs["slug"]))


@extend_schema(tags=["public"])
class PublicApplicationCreateView(APIView):
    """POST public/companies/{slug}/applications/ — multipart, no auth, 10/hour per IP."""

    tenant_exempt = PUBLIC_EXEMPT
    authentication_classes: list = []
    permission_classes = [AllowAny]
    parser_classes = [MultiPartParser, FormParser]
    throttle_classes = [PublicApplyRateThrottle]

    @extend_schema(
        request={"multipart/form-data": PublicApplicationSerializer},
        responses={
            201: PublicApplicationResultSerializer,
            400: OpenApiResponse(description="validation_error / invalid_file"),
            404: OpenApiResponse(description="not_found (unknown company)"),
            409: OpenApiResponse(description="job_not_open / duplicate_application"),
            429: OpenApiResponse(description="throttled"),
        },
    )
    def post(self, request, slug):
        company = public_company(slug)
        body = PublicApplicationSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        data = body.validated_data
        application = services.apply_to_job(
            company=company,
            data=services.ApplicantData(
                job_id=data["job"],
                full_name=data["full_name"],
                email=data["email"],
                phone=data.get("phone", ""),
                cover_letter=data.get("cover_letter", ""),
            ),
            cv=data["cv"],
            ip=client_ip(request),
        )
        result = {"id": application.pk, "job": application.job_id, "status": application.status}
        return Response(result, status=status.HTTP_201_CREATED)
