from django.db.models import Q
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.models import Role
from apps.accounts.permissions import HasRole
from apps.core.tenancy import TenantScopedViewSetMixin
from apps.core.utils import client_ip

from . import services
from .filters import ReviewFilter
from .models import Review, ReviewStatus
from .serializers import AcknowledgeSerializer, ReviewCreateSerializer, ReviewSerializer, ReviewUpdateSerializer

IsHROrManager = HasRole(Role.HR_ADMIN, Role.HIRING_MANAGER)
WRITE_ACTIONS = ("create", "partial_update", "submit")


def review_scope(queryset, user):
    """SPEC §7 + D-49: HR all; HM reviews they wrote, of their team, or of themself; everyone else
    their own. A draft is never visible to the reviewed employee (404), whatever their role."""
    if user.role == Role.HIRING_MANAGER:
        queryset = queryset.filter(Q(reviewer=user) | Q(employee__manager__user=user) | Q(employee__user=user))
    elif user.role != Role.HR_ADMIN:
        queryset = queryset.filter(employee__user=user)
    return queryset.exclude(employee__user=user, status=ReviewStatus.DRAFT)


@extend_schema(tags=["reviews"])
class ReviewViewSet(
    TenantScopedViewSetMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Performance reviews (F11, BR-31). Create / edit (draft) / submit: HR or the employee's manager,
    never oneself (403). Acknowledge: the reviewed employee, once submitted. No delete."""

    queryset = Review.objects.select_related("employee__user", "employee__department", "employee__manager", "reviewer")
    serializer_class = ReviewSerializer
    filterset_class = ReviewFilter
    search_fields = ["employee__user__full_name", "employee__employee_no", "period"]
    ordering_fields = ["period", "created_at", "overall", "status"]
    ordering = ["-period", "employee__employee_no", "id"]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_permissions(self):
        if self.action in WRITE_ACTIONS:
            return [IsHROrManager()]
        return super().get_permissions()

    def get_queryset(self):
        return review_scope(super().get_queryset(), self.request.user)

    def _respond(self, obj, code=status.HTTP_200_OK):
        return Response(ReviewSerializer(self.get_queryset().get(pk=obj.pk)).data, status=code)

    @extend_schema(
        request=ReviewCreateSerializer,
        responses={
            201: ReviewSerializer,
            400: OpenApiResponse(description="validation_error (period format / duplicate period / rating 1–5)"),
            403: OpenApiResponse(description="forbidden (yourself / not HR or the manager)"),
        },
    )
    def create(self, request, *args, **kwargs):
        body = ReviewCreateSerializer(data=request.data, context=self.get_serializer_context())
        body.is_valid(raise_exception=True)
        data = dict(body.validated_data)
        employee = data.pop("employee")
        review = services.create_review(actor=request.user, employee=employee, data=data, ip=client_ip(request))
        return self._respond(review, status.HTTP_201_CREATED)

    @extend_schema(
        request=ReviewUpdateSerializer,
        responses={
            200: ReviewSerializer,
            403: OpenApiResponse(description="forbidden"),
            409: OpenApiResponse(description="invalid_transition (submitted reviews are read-only)"),
        },
    )
    def partial_update(self, request, *args, **kwargs):
        review = self.get_object()
        body = ReviewUpdateSerializer(data=request.data, partial=True, context=self.get_serializer_context())
        body.is_valid(raise_exception=True)
        review = services.update_review(review, request.user, body.validated_data, client_ip(request))
        return self._respond(review)

    @extend_schema(
        request=None,
        responses={
            200: ReviewSerializer,
            400: OpenApiResponse(description="validation_error (ratings missing)"),
            403: OpenApiResponse(description="forbidden"),
            409: OpenApiResponse(description="invalid_transition"),
        },
    )
    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        return self._respond(services.submit(self.get_object(), request.user, client_ip(request)))

    @extend_schema(
        request=AcknowledgeSerializer,
        responses={
            200: ReviewSerializer,
            403: OpenApiResponse(description="forbidden (not the reviewed employee)"),
            409: OpenApiResponse(description="invalid_transition (not submitted)"),
        },
    )
    @action(detail=True, methods=["post"])
    def acknowledge(self, request, pk=None):
        body = AcknowledgeSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        review = services.acknowledge(self.get_object(), request.user, body.validated_data["comment"], client_ip(request))
        return self._respond(review)
