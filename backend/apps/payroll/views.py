from django.db.models import Count, DecimalField, Sum, Value
from django.db.models.functions import Coalesce
from django.http import HttpResponse
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.models import Role
from apps.accounts.permissions import HasRole
from apps.core.tenancy import TenantScopedViewSetMixin
from apps.core.utils import client_ip

from . import services
from .filters import PayrollInputFilter, PayrollPeriodFilter, PayslipFilter
from .models import PayrollInput, PayrollPeriod, PayrollStatus
from .serializers import (
    PayrollInputSerializer,
    PayrollInputUpdateSerializer,
    PayrollPeriodCreateSerializer,
    PayrollPeriodSerializer,
    PayrollReturnSerializer,
    PayslipSerializer,
)

# SPEC §7 Payroll row (BR-30): Payroll Officer prepares, HR Admin approves / returns; both read.
PAYROLL_READERS = HasRole(Role.HR_ADMIN, Role.PAYROLL_OFFICER)
IsPayrollOfficer = HasRole(Role.PAYROLL_OFFICER)
IsHRAdmin = HasRole(Role.HR_ADMIN)
PAYROLL_ACTIONS = {"create": IsPayrollOfficer, "recalculate": IsPayrollOfficer, "submit": IsPayrollOfficer,
                   "approve": IsHRAdmin, "return_": IsHRAdmin}
ZERO_MONEY = Value(0, output_field=DecimalField(max_digits=14, decimal_places=2))
CSV_BOM = "﻿"


@extend_schema(tags=["payroll"])
class PayrollPeriodViewSet(
    TenantScopedViewSetMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    """Payroll periods (F10). Payroll Officer: generate, recalculate, submit. HR Admin: approve,
    return. Both read every period and export. Other roles → 403 (SPEC §7)."""

    queryset = PayrollPeriod.objects.select_related("prepared_by", "approved_by")
    serializer_class = PayrollPeriodSerializer
    filterset_class = PayrollPeriodFilter
    ordering_fields = ["month", "created_at"]
    ordering = ["-month", "-id"]

    def get_permissions(self):
        return [PAYROLL_ACTIONS.get(self.action, PAYROLL_READERS)()]

    def get_queryset(self):
        return super().get_queryset().annotate(
            input_count=Count("inputs"),
            total_gross=Coalesce(Sum("inputs__gross"), ZERO_MONEY),
            total_net=Coalesce(Sum("inputs__net"), ZERO_MONEY),
        )

    def _respond(self, period, code=status.HTTP_200_OK):
        fresh = self.get_queryset().get(pk=period.pk)
        return Response(PayrollPeriodSerializer(fresh, context=self.get_serializer_context()).data, status=code)

    @extend_schema(
        request=PayrollPeriodCreateSerializer,
        responses={201: PayrollPeriodSerializer, 409: OpenApiResponse(description="period_exists (BR-26)")},
    )
    def create(self, request, *args, **kwargs):
        body = PayrollPeriodCreateSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        period = services.generate_period(self.company, body.validated_data["month"], request.user, client_ip(request))
        return self._respond(period, status.HTTP_201_CREATED)

    @extend_schema(
        request=None,
        responses={
            200: PayrollPeriodSerializer,
            400: OpenApiResponse(description="negative_net (nothing changed)"),
            409: OpenApiResponse(description="invalid_transition (not draft) / payroll_locked"),
        },
    )
    @action(detail=True, methods=["post"])
    def recalculate(self, request, pk=None):
        return self._respond(services.recalculate(self.get_object(), request.user, client_ip(request)))

    @extend_schema(request=None, responses={200: PayrollPeriodSerializer, 409: OpenApiResponse()})
    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        return self._respond(services.submit(self.get_object(), request.user, client_ip(request)))

    @extend_schema(
        request=None,
        responses={
            200: PayrollPeriodSerializer,
            403: OpenApiResponse(description="forbidden: not HR, or HR who prepared it (BR-30)"),
            409: OpenApiResponse(description="invalid_transition / payroll_locked"),
        },
    )
    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return self._respond(services.approve(self.get_object(), request.user, client_ip(request)))

    @extend_schema(
        request=PayrollReturnSerializer,
        responses={200: PayrollPeriodSerializer, 409: OpenApiResponse(description="invalid_transition")},
    )
    @action(detail=True, methods=["post"], url_path="return", url_name="return")
    def return_(self, request, pk=None):
        body = PayrollReturnSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        period = services.return_period(
            self.get_object(), request.user, body.validated_data["return_note"], client_ip(request)
        )
        return self._respond(period)

    @extend_schema(responses={(200, "text/csv"): OpenApiResponse(description="CSV of the period's inputs")})
    @action(detail=True, methods=["get"])
    def export(self, request, pk=None):
        period = self.get_object()
        content = services.export_csv(period, request.user, client_ip(request))
        # UTF-8 BOM first, so Excel reads the file as UTF-8 (names with accents, "—") (D-46).
        response = HttpResponse(CSV_BOM + content, content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="payroll-{period.month:%Y-%m}.csv"'
        return response


@extend_schema(tags=["payroll"])
class PayrollInputViewSet(
    TenantScopedViewSetMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Payroll inputs. HR and Payroll read; Payroll Officer PATCHes allowances, other_deductions
    and note while the period is draft (BR-28); totals are computed server-side."""

    queryset = PayrollInput.objects.select_related("period")
    serializer_class = PayrollInputSerializer
    filterset_class = PayrollInputFilter
    search_fields = ["employee_name", "employee_no"]
    ordering_fields = ["employee_no", "employee_name", "net", "gross"]
    ordering = ["employee_no", "id"]
    http_method_names = ["get", "patch", "head", "options"]

    def get_permissions(self):
        return [IsPayrollOfficer() if self.action == "partial_update" else PAYROLL_READERS()]

    @extend_schema(
        request=PayrollInputUpdateSerializer,
        responses={
            200: PayrollInputSerializer,
            400: OpenApiResponse(description="validation_error (read-only field, net below zero)"),
            409: OpenApiResponse(description="payroll_locked (approved) / invalid_transition (in review)"),
        },
    )
    def partial_update(self, request, *args, **kwargs):
        item = self.get_object()
        body = PayrollInputUpdateSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        item = services.update_input(item, request.user, body.validated_data, client_ip(request))
        fresh = self.get_queryset().get(pk=item.pk)
        return Response(self.get_serializer(fresh).data)


@extend_schema(tags=["payroll"])
class PayslipViewSet(TenantScopedViewSetMixin, viewsets.ReadOnlyModelViewSet):
    """Payslips: inputs of APPROVED periods only (draft / in review never appear). HR and Payroll
    see everyone's; every other role (Hiring Manager included, D-12/D-32) only their own — anyone
    else's → 404 (D-45)."""

    queryset = PayrollInput.objects.select_related("period", "company").filter(period__status=PayrollStatus.APPROVED)
    serializer_class = PayslipSerializer
    filterset_class = PayslipFilter
    search_fields = ["employee_name", "employee_no"]
    ordering_fields = ["period__month", "employee_no"]
    ordering = ["-period__month", "employee_no", "id"]
    permission_classes = [HasRole(*Role.values)]

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.role in (Role.HR_ADMIN, Role.PAYROLL_OFFICER):
            return queryset
        return queryset.filter(employee__user=self.request.user)
