from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse
from django.db.models import Q
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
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
from .filters import ApplicationFilter, InterviewFilter, JobFilter, OfferFilter, PublicJobFilter
from .models import Application, Interview, Job, Offer
from .serializers import (
    ApplicationDetailSerializer,
    ApplicationSerializer,
    ApplicationTransitionSerializer,
    CandidateScoreSerializer,
    InterviewCompleteSerializer,
    InterviewSerializer,
    JobSerializer,
    OfferAcceptResponseSerializer,
    OfferLetterSerializer,
    OfferSerializer,
    PublicApplicationResultSerializer,
    PublicApplicationSerializer,
    PublicJobSerializer,
    ReasonSerializer,
)
from .throttles import PublicApplyRateThrottle

PUBLIC_EXEMPT = "public: scoped by company slug"


def _is_hiring_manager(user) -> bool:
    return getattr(user, "role", None) == Role.HIRING_MANAGER


def _forbid():
    raise PermissionDenied("You do not have permission to perform this action.", code="forbidden")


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
        queryset = services.with_score_totals(super().get_queryset())
        if _is_hiring_manager(self.request.user):
            queryset = queryset.filter(job__hiring_manager=self.request.user)
        if self.action == "retrieve":
            queryset = queryset.prefetch_related("scores__scorer", "interviews__interviewer")
        return queryset

    def get_serializer_class(self):
        if self.action == "retrieve":
            return ApplicationDetailSerializer
        return super().get_serializer_class()

    @extend_schema(methods=["GET"], request=None, responses=CandidateScoreSerializer(many=True))
    @extend_schema(
        methods=["POST"],
        request=CandidateScoreSerializer,
        responses={
            200: CandidateScoreSerializer,
            201: CandidateScoreSerializer,
            409: OpenApiResponse(description="invalid_stage"),
        },
    )
    @action(detail=True, methods=["get", "post"], pagination_class=None, filterset_class=None)
    def scores(self, request, pk=None):
        """F03 / BR-07. GET: all scores. POST: your score (1-5 x 3); a second POST updates it.
        Only while the application is in screening or interview."""
        application = self.get_object()
        if request.method == "GET":
            scores = application.scores.select_related("scorer")
            return Response(CandidateScoreSerializer(scores, many=True).data)
        body = CandidateScoreSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        score, created = services.upsert_score(
            application=application,
            scorer=request.user,
            data=body.validated_data,
            ip=client_ip(request),
        )
        return Response(
            CandidateScoreSerializer(score).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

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


# --- interviews (F04) --------------------------------------------------------------------------------


@extend_schema(tags=["interviews"])
class InterviewViewSet(TenantScopedViewSetMixin, viewsets.ModelViewSet):
    """Interview board. HR: all. Hiring Manager: interviews for own jobs or where they are the
    interviewer (others → 404). Schedule / edit / delete / cancel: HR or the job's hiring
    manager (an HM who is only the interviewer → 403). Complete / no_show: also the interviewer."""

    queryset = Interview.objects.select_related(
        "application__candidate", "application__job", "interviewer"
    )
    serializer_class = InterviewSerializer
    permission_classes = [IsHROrHiringManager]
    filterset_class = InterviewFilter
    search_fields = ["application__candidate__full_name", "application__job__title"]
    ordering_fields = ["scheduled_at", "created_at", "status"]
    ordering = ["scheduled_at", "id"]

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        if _is_hiring_manager(user):
            queryset = queryset.filter(Q(application__job__hiring_manager=user) | Q(interviewer=user))
        return queryset

    def get_serializer(self, *args, **kwargs):
        serializer = super().get_serializer(*args, **kwargs)
        fields = getattr(serializer, "fields", None)
        application = fields.get("application") if fields is not None else None
        if (
            application is not None
            and not application.read_only
            and _is_hiring_manager(self.request.user)
        ):
            # An HM schedules only for own jobs; another job's application id behaves like a
            # non-existent one (400 field error).
            application.queryset = Application.objects.filter(job__hiring_manager=self.request.user)
        return serializer

    def _require(self, interview, *, interviewer_allowed=False):
        user = self.request.user
        if user.role == Role.HR_ADMIN:
            return
        if interview.application.job.hiring_manager_id == user.pk:
            return
        if interviewer_allowed and interview.interviewer_id == user.pk:
            return
        _forbid()

    def _respond(self, interview):
        fresh = self.get_queryset().get(pk=interview.pk)
        return Response(self.get_serializer(fresh).data)

    def perform_create(self, serializer):
        data = dict(serializer.validated_data)
        serializer.instance = services.schedule_interview(
            application=data.pop("application"),
            actor=self.request.user,
            data=data,
            ip=client_ip(self.request),
        )

    def perform_update(self, serializer):
        self._require(serializer.instance)
        serializer.instance = services.update_interview(
            interview=serializer.instance,
            actor=self.request.user,
            data=serializer.validated_data,
            ip=client_ip(self.request),
        )

    def perform_destroy(self, instance):
        self._require(instance)
        services.delete_interview(
            interview=instance, actor=self.request.user, ip=client_ip(self.request)
        )

    @extend_schema(request=InterviewCompleteSerializer, responses=InterviewSerializer)
    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        """scheduled → completed (feedback required, rating 1–5)."""
        interview = self.get_object()
        self._require(interview, interviewer_allowed=True)
        body = InterviewCompleteSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        services.complete_interview(
            interview=interview,
            actor=request.user,
            feedback=body.validated_data.get("feedback", ""),
            rating=body.validated_data.get("rating"),
            ip=client_ip(request),
        )
        return self._respond(interview)

    @extend_schema(request=None, responses=InterviewSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        """scheduled → cancelled."""
        interview = self.get_object()
        self._require(interview)
        services.cancel_interview(interview=interview, actor=request.user, ip=client_ip(request))
        return self._respond(interview)

    @extend_schema(request=None, responses=InterviewSerializer)
    @action(detail=True, methods=["post"])
    def no_show(self, request, pk=None):
        """scheduled → no_show."""
        interview = self.get_object()
        self._require(interview, interviewer_allowed=True)
        services.no_show_interview(interview=interview, actor=request.user, ip=client_ip(request))
        return self._respond(interview)


# --- offers (F05) ------------------------------------------------------------------------------------


@extend_schema(tags=["offers"])
class OfferViewSet(
    TenantScopedViewSetMixin,
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Offers. HR: create (draft), edit while draft, submit, approve, send, accept, decline.
    Hiring Manager: read offers for own jobs (others → 404; writes → 403). No delete."""

    queryset = Offer.objects.select_related(
        "company", "application__candidate", "application__job__department"
    )
    serializer_class = OfferSerializer
    filterset_class = OfferFilter
    search_fields = ["application__candidate__full_name", "application__job__title"]
    ordering_fields = ["created_at", "status", "expires_at"]
    ordering = ["-created_at", "-id"]

    READ_ACTIONS = {"list", "retrieve", "letter"}

    def get_permissions(self):
        if self.action in self.READ_ACTIONS:
            return [IsHROrHiringManager()]
        return [IsHRAdmin()]

    def get_queryset(self):
        queryset = super().get_queryset()
        if _is_hiring_manager(self.request.user):
            queryset = queryset.filter(application__job__hiring_manager=self.request.user)
        return queryset

    def _respond(self, offer):
        fresh = self.get_queryset().get(pk=offer.pk)
        return Response(self.get_serializer(fresh).data)

    def perform_create(self, serializer):
        data = serializer.validated_data
        serializer.instance = services.create_offer(
            application=data["application"],
            actor=self.request.user,
            salary=data["salary"],
            start_date=data["start_date"],
            ip=client_ip(self.request),
        )

    def perform_update(self, serializer):
        serializer.instance = services.update_offer(
            offer=serializer.instance,
            actor=self.request.user,
            data=serializer.validated_data,
            ip=client_ip(self.request),
        )

    @extend_schema(request=None, responses=OfferSerializer)
    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        """draft → pending_approval."""
        offer = services.submit_offer(
            offer=self.get_object(), actor=request.user, ip=client_ip(request)
        )
        return self._respond(offer)

    @extend_schema(request=None, responses=OfferSerializer)
    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        """pending_approval → approved."""
        offer = services.approve_offer(
            offer=self.get_object(), actor=request.user, ip=client_ip(request)
        )
        return self._respond(offer)

    @extend_schema(request=None, responses=OfferSerializer)
    @action(detail=True, methods=["post"])
    def send(self, request, pk=None):
        """approved → sent (expires in 7 days); application → offered."""
        offer = services.send_offer(offer=self.get_object(), actor=request.user, ip=client_ip(request))
        return self._respond(offer)

    @extend_schema(
        request=None,
        responses={
            200: OfferAcceptResponseSerializer,
            409: OpenApiResponse(description="invalid_transition / offer_expired / email_in_use"),
        },
    )
    @action(detail=True, methods=["post"])
    def accept(self, request, pk=None):
        """sent → accepted; application → hired; the job closes when filled; the employee is
        created (BR-14). Idempotent: a repeat returns the same employee and temp_password null."""
        result = services.accept_offer(self.get_object().pk, request.user, ip=client_ip(request))
        fresh = self.get_queryset().get(pk=result.offer.pk)
        employee = result.employee
        body = {
            **self.get_serializer(fresh).data,
            "employee": (
                {"id": employee.pk, "employee_no": employee.employee_no} if employee else None
            ),
            "temp_password": result.temp_password,
        }
        return Response(body)

    @extend_schema(
        request=None,
        responses={
            200: OfferSerializer,
            409: OpenApiResponse(description="invalid_transition / offer_expired"),
        },
    )
    @action(detail=True, methods=["post"])
    def decline(self, request, pk=None):
        """sent → declined; application → rejected (offer_declined); the job stays open."""
        offer = services.decline_offer(
            offer=self.get_object(), actor=request.user, ip=client_ip(request)
        )
        return self._respond(offer)

    @extend_schema(request=None, responses=OfferLetterSerializer)
    @action(detail=True, methods=["get"])
    def letter(self, request, pk=None):
        """Data for the offer letter's HTML print view (D-10)."""
        return Response(OfferLetterSerializer(services.offer_letter(self.get_object())).data)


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
