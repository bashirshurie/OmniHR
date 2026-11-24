from django.conf import settings
from django.http import Http404
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema, inline_serializer
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role
from apps.accounts.permissions import HasRoleOrReadOnly
from apps.core.exceptions import BusinessRuleError
from apps.core.tenancy import TenantScopedViewSetMixin
from apps.core.utils import client_ip
from apps.employees.models import Employee
from apps.employees.views import employee_scope

from . import services
from .calculations import WEEKDAY_CODES, work_weekdays
from .filters import LeaveBalanceFilter, LeaveLedgerFilter, LeaveRequestFilter, PublicHolidayFilter
from .models import LeaveBalance, LeaveLedger, LeaveRequest, LeaveType, PublicHoliday
from .serializers import (
    LeaveBalanceSerializer,
    LeaveDecisionSerializer,
    LeaveLedgerSerializer,
    LeavePreviewQuerySerializer,
    LeavePreviewSerializer,
    LeaveRequestCreateSerializer,
    LeaveRequestSerializer,
    LeaveTypeSerializer,
    PublicHolidaySerializer,
)

# Leave and attendance are read by HR and the Payroll Officer for everyone (SPEC §7, D-32).
SEE_ALL = (Role.HR_ADMIN, Role.PAYROLL_OFFICER)


def own_employee(user) -> Employee:
    employee = Employee.objects.filter(user=user).first()
    if employee is None:
        raise BusinessRuleError("forbidden", "Your account has no employee record.", status=403)
    return employee


class _SettingViewSet(TenantScopedViewSetMixin, viewsets.ModelViewSet):
    """Every role reads; HR Admin creates/edits/deletes (SPEC §7 Admin/settings). Changes audited."""

    permission_classes = [HasRoleOrReadOnly(Role.HR_ADMIN)]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def perform_create(self, serializer):
        super().perform_create(serializer)
        services.audit_setting(
            serializer.instance, self.request.user, "created", serializer.validated_data, client_ip(self.request)
        )

    def perform_update(self, serializer):
        self.ensure_editable(serializer.instance, serializer.validated_data)
        serializer.save()
        services.audit_setting(
            serializer.instance, self.request.user, "updated", serializer.validated_data, client_ip(self.request)
        )


@extend_schema(tags=["leave"])
class LeaveTypeViewSet(_SettingViewSet):
    """Leave types (F08). Delete or a `requires_balance` change on a type in use → `in_use` (D-35)."""

    queryset = LeaveType.objects.all()
    serializer_class = LeaveTypeSerializer
    search_fields = ["name"]
    ordering_fields = ["name", "created_at"]
    ordering = ["name"]
    filterset_fields = ["is_paid", "requires_balance"]

    def ensure_editable(self, instance, data):
        services.ensure_leave_type_editable(instance, data)

    @extend_schema(responses={204: None, 409: OpenApiResponse(description="in_use")})
    def destroy(self, request, *args, **kwargs):
        services.delete_leave_type(self.get_object(), request.user, client_ip(request))
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(tags=["leave"])
class PublicHolidayViewSet(_SettingViewSet):
    """Public holidays of the company (BR-17). A holiday inside a pending/approved request cannot be
    deleted or moved (`in_use`, D-35); stored request days are never recalculated."""

    queryset = PublicHoliday.objects.all()
    serializer_class = PublicHolidaySerializer
    filterset_class = PublicHolidayFilter
    search_fields = ["name"]
    ordering_fields = ["date", "name"]
    ordering = ["date"]

    def ensure_editable(self, instance, data):
        services.ensure_holiday_editable(instance, data)

    @extend_schema(responses={204: None, 409: OpenApiResponse(description="in_use")})
    def destroy(self, request, *args, **kwargs):
        services.delete_holiday(self.get_object(), request.user, client_ip(request))
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(tags=["leave"])
class LeaveBalanceViewSet(TenantScopedViewSetMixin, viewsets.ReadOnlyModelViewSet):
    """Balances (read-only; changed only by requests and grants). Scope: HR/Payroll all, HM team ∪
    self, others self."""

    queryset = LeaveBalance.objects.select_related("employee__user", "leave_type")
    serializer_class = LeaveBalanceSerializer
    filterset_class = LeaveBalanceFilter
    search_fields = ["employee__user__full_name", "employee__employee_no", "leave_type__name"]
    ordering_fields = ["year", "employee__employee_no", "leave_type__name"]
    ordering = ["-year", "employee__employee_no", "leave_type__name"]

    def get_queryset(self):
        return employee_scope(super().get_queryset(), self.request.user, prefix="employee__", see_all=SEE_ALL)


@extend_schema(tags=["leave"])
class LeaveLedgerViewSet(TenantScopedViewSetMixin, viewsets.ReadOnlyModelViewSet):
    """Append-only ledger of every balance change (BR-22). Same scope as balances."""

    queryset = LeaveLedger.objects.select_related("balance__leave_type", "actor")
    serializer_class = LeaveLedgerSerializer
    filterset_class = LeaveLedgerFilter
    ordering_fields = ["created_at"]
    ordering = ["-created_at", "-id"]

    def get_queryset(self):
        return employee_scope(
            super().get_queryset(), self.request.user, prefix="balance__employee__", see_all=SEE_ALL
        )


@extend_schema(tags=["leave"])
class LeaveRequestViewSet(
    TenantScopedViewSetMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    """Leave requests (F08). Create: own (HR for anyone, may backdate). Approve/reject: the employee's
    manager or HR, never oneself (BR-20, D-38). Cancel: owner or HR (BR-21). Scope: HR/Payroll all,
    HM team ∪ self, others self; out of scope → 404. `?status=pending` gives the approvals queue."""

    queryset = LeaveRequest.objects.select_related(
        "employee__user", "employee__manager", "leave_type", "decided_by"
    )
    serializer_class = LeaveRequestSerializer
    filterset_class = LeaveRequestFilter
    search_fields = ["employee__user__full_name", "employee__employee_no", "reason"]
    ordering_fields = ["start_date", "created_at", "days"]
    ordering = ["-start_date", "-id"]

    def get_queryset(self):
        return employee_scope(super().get_queryset(), self.request.user, prefix="employee__", see_all=SEE_ALL)

    def _respond(self, obj, code=status.HTTP_200_OK):
        fresh = self.get_queryset().get(pk=obj.pk)
        return Response(self.get_serializer(fresh).data, status=code)

    @extend_schema(
        request=LeaveRequestCreateSerializer,
        responses={
            201: LeaveRequestSerializer,
            403: OpenApiResponse(description="forbidden (someone else's leave, not HR)"),
            409: OpenApiResponse(description="insufficient_balance / leave_overlap / employee_not_eligible"),
        },
    )
    def create(self, request, *args, **kwargs):
        serializer = LeaveRequestCreateSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        employee = data.pop("employee", None) or own_employee(request.user)
        leave = services.create_request(actor=request.user, employee=employee, ip=client_ip(request), **data)
        return self._respond(leave, status.HTTP_201_CREATED)

    @extend_schema(
        parameters=[
            OpenApiParameter("leave_type", int, required=True),
            OpenApiParameter("start_date", str, required=True, description="YYYY-MM-DD"),
            OpenApiParameter("end_date", str, required=True, description="YYYY-MM-DD"),
            OpenApiParameter("employee", int, description="Default: yourself; must be in your scope"),
        ],
        responses={200: LeavePreviewSerializer},
    )
    @action(detail=False, methods=["get"])
    def preview(self, request):
        """Working days (holidays and weekends excluded) and the available balance, before submitting."""
        query = LeavePreviewQuerySerializer(data=request.query_params, context=self.get_serializer_context())
        query.is_valid(raise_exception=True)
        data = query.validated_data
        if "employee" in data:
            employees = employee_scope(self.scope(Employee.objects.all()), request.user, see_all=SEE_ALL)
            employee = employees.filter(pk=data["employee"]).first()
            if employee is None:
                raise Http404
        else:
            employee = own_employee(request.user)
        result = services.preview(employee, data["leave_type"], data["start_date"], data["end_date"])
        return Response(LeavePreviewSerializer(result).data)

    def _decision(self, request, fn):
        body = LeaveDecisionSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        leave = fn(self.get_object(), request.user, body.validated_data["decision_note"], client_ip(request))
        return self._respond(leave)

    @extend_schema(
        request=LeaveDecisionSerializer,
        responses={
            200: LeaveRequestSerializer,
            403: OpenApiResponse(description="forbidden (own request / not the manager or HR)"),
            409: OpenApiResponse(description="invalid_transition / insufficient_balance"),
        },
    )
    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return self._decision(request, services.approve)

    @extend_schema(
        request=LeaveDecisionSerializer,
        responses={200: LeaveRequestSerializer, 403: OpenApiResponse(), 409: OpenApiResponse()},
    )
    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        return self._decision(request, services.reject)

    @extend_schema(
        request=None,
        responses={
            200: LeaveRequestSerializer,
            403: OpenApiResponse(description="forbidden (not the owner or HR)"),
            409: OpenApiResponse(description="invalid_transition (already started / decided)"),
        },
    )
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        leave = services.cancel(self.get_object(), request.user, client_ip(request))
        return self._respond(leave)


@extend_schema(
    tags=["leave"],
    responses=inline_serializer(
        "BusinessCalendar",
        {
            "work_week": serializers.ListField(child=serializers.CharField()),
            "weekend": serializers.ListField(child=serializers.CharField()),
            "work_day_hours": serializers.IntegerField(),
            "timezone": serializers.CharField(),
        },
    ),
)
class CalendarView(APIView):
    """GET calendar/ — the effective business calendar (D-08, D-41): working weekdays as configured
    (`WORK_WEEK`), the weekend, hours per day and the business time zone. Any signed-in user."""

    tenant_exempt = "Server-wide calendar settings; reads no company data."

    def get(self, request):
        weekdays = work_weekdays()
        return Response(
            {
                "work_week": [code.strip().upper() for code in settings.WORK_WEEK],
                "weekend": [code for i, code in enumerate(WEEKDAY_CODES) if i not in weekdays],
                "work_day_hours": settings.WORK_DAY_HOURS,
                "timezone": settings.TIME_ZONE,  # business dates are Africa/Nairobi (A-02)
            }
        )
