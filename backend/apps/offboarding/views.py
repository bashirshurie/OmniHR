from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.models import Role
from apps.accounts.permissions import HasRole
from apps.core.tenancy import TenantScopedViewSetMixin
from apps.core.utils import client_ip
from apps.employees.views import employee_scope

from . import services
from .filters import OffboardingFilter
from .models import Offboarding
from .serializers import OffboardingCreateSerializer, OffboardingSerializer

# SPEC §7 + D-48: HR all; HM team ∪ own; Payroll Officer read all; Employee own (read).
SEE_ALL = (Role.HR_ADMIN, Role.PAYROLL_OFFICER)
IsHRAdmin = HasRole(Role.HR_ADMIN)
IsHROrManager = HasRole(Role.HR_ADMIN, Role.HIRING_MANAGER)
ACTION_PERMISSIONS = {
    "create": IsHROrManager,
    "complete_item": IsHROrManager,
    "complete": IsHRAdmin,
    "cancel": IsHRAdmin,
}


@extend_schema(tags=["offboarding"])
class OffboardingViewSet(
    TenantScopedViewSetMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    """Offboarding (F12, BR-32). Initiate: HR or the employee's manager. Checklist: HR any item,
    manager handover / equipment. Complete / cancel: HR. Never deleted. Out of scope → 404."""

    queryset = Offboarding.objects.select_related(
        "employee__user", "employee__department", "employee__manager", "initiated_by", "completed_by"
    )
    serializer_class = OffboardingSerializer
    filterset_class = OffboardingFilter
    search_fields = ["employee__user__full_name", "employee__employee_no"]
    ordering_fields = ["last_day", "created_at", "status"]
    ordering = ["last_day", "id"]

    def get_permissions(self):
        permission = ACTION_PERMISSIONS.get(self.action)
        return [permission()] if permission else super().get_permissions()

    def get_queryset(self):
        return employee_scope(super().get_queryset(), self.request.user, prefix="employee__", see_all=SEE_ALL)

    def _respond(self, obj, code=status.HTTP_200_OK):
        return Response(self.get_serializer(self.get_queryset().get(pk=obj.pk)).data, status=code)

    @extend_schema(
        request=OffboardingCreateSerializer,
        responses={
            201: OffboardingSerializer,
            403: OpenApiResponse(description="forbidden (not HR / not the manager / yourself)"),
            409: OpenApiResponse(description="employee_not_eligible / invalid_transition (already offboarding)"),
        },
    )
    def create(self, request, *args, **kwargs):
        body = OffboardingCreateSerializer(data=request.data, context=self.get_serializer_context())
        body.is_valid(raise_exception=True)
        offboarding = services.initiate(actor=request.user, ip=client_ip(request), **body.validated_data)
        return self._respond(offboarding, status.HTTP_201_CREATED)

    @extend_schema(
        request=None,
        responses={
            200: OffboardingSerializer,
            403: OpenApiResponse(description="forbidden"),
            409: OpenApiResponse(description="invalid_transition"),
        },
    )
    @action(detail=True, methods=["post"], url_path=r"checklist/(?P<key>[a-z_]+)/complete")
    def complete_item(self, request, pk=None, key=None):
        offboarding = services.complete_item(self.get_object(), key, request.user, client_ip(request))
        return self._respond(offboarding)

    @extend_schema(
        request=None,
        responses={
            200: OffboardingSerializer,
            403: OpenApiResponse(description="forbidden (not HR)"),
            409: OpenApiResponse(description="invalid_transition (before last_day) / checklist_incomplete"),
        },
    )
    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        return self._respond(services.complete(self.get_object(), request.user, client_ip(request)))

    @extend_schema(
        request=None,
        responses={
            200: OffboardingSerializer,
            403: OpenApiResponse(description="forbidden (not HR)"),
            409: OpenApiResponse(description="invalid_transition"),
        },
    )
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        return self._respond(services.cancel(self.get_object(), request.user, client_ip(request)))
