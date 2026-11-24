from datetime import date

from django.http import Http404
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsHRAdmin
from apps.core.tenancy import TenantScopedAPIViewMixin, TenantScopedViewSetMixin
from apps.core.utils import client_ip
from apps.employees.models import Employee
from apps.employees.views import employee_scope
from apps.leave.views import SEE_ALL, own_employee

from . import services
from .filters import AttendanceFilter
from .models import Attendance
from .serializers import (
    AttendanceCorrectSerializer,
    AttendanceSerializer,
    TimesheetQuerySerializer,
    TimesheetSerializer,
)


@extend_schema(tags=["attendance"])
class AttendanceViewSet(TenantScopedViewSetMixin, viewsets.ReadOnlyModelViewSet):
    """Attendance (F09). Everyone clocks in/out for themself (BR-23, BR-25). Read scope: HR/Payroll
    all, HM team ∪ self, others self (404 outside). HR corrects with a reason (BR-24, D-36)."""

    queryset = Attendance.objects.select_related("employee__user", "corrected_by")
    serializer_class = AttendanceSerializer
    filterset_class = AttendanceFilter
    search_fields = ["employee__user__full_name", "employee__employee_no"]
    ordering_fields = ["date", "hours", "created_at"]
    ordering = ["-date", "employee__employee_no"]

    def get_permissions(self):
        if self.action == "correct":
            return [IsHRAdmin()]
        return super().get_permissions()

    def get_queryset(self):
        return employee_scope(super().get_queryset(), self.request.user, prefix="employee__", see_all=SEE_ALL)

    def _respond(self, record, code=status.HTTP_200_OK):
        fresh = self.get_queryset().get(pk=record.pk)
        return Response(self.get_serializer(fresh).data, status=code)

    @extend_schema(
        request=None,
        responses={201: AttendanceSerializer, 409: OpenApiResponse(description="already_clocked_in / on_leave")},
    )
    @action(detail=False, methods=["post"], url_path="clock-in")
    def clock_in(self, request):
        return self._respond(services.clock_in(request.user, client_ip(request)), status.HTTP_201_CREATED)

    @extend_schema(
        request=None,
        responses={200: AttendanceSerializer, 409: OpenApiResponse(description="not_clocked_in / already_clocked_out")},
    )
    @action(detail=False, methods=["post"], url_path="clock-out")
    def clock_out(self, request):
        return self._respond(services.clock_out(request.user, client_ip(request)))

    @extend_schema(
        request=AttendanceCorrectSerializer,
        responses={200: AttendanceSerializer, 403: OpenApiResponse(), 409: OpenApiResponse(description="invalid_transition")},
    )
    @action(detail=True, methods=["post"])
    def correct(self, request, pk=None):
        body = AttendanceCorrectSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        record = services.correct(self.get_object(), request.user, **body.validated_data, ip=client_ip(request))
        return self._respond(record)


@extend_schema(
    tags=["attendance"],
    parameters=[
        OpenApiParameter("month", str, required=True, description="YYYY-MM"),
        OpenApiParameter("employee", int, description="Default: yourself; must be in your scope (else 404)"),
    ],
    responses={200: TimesheetSerializer},
)
class TimesheetView(TenantScopedAPIViewMixin, APIView):
    """GET timesheets/?employee=&month=YYYY-MM — one row per calendar day plus totals (D-37)."""

    def get(self, request):
        query = TimesheetQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        data = query.validated_data
        if "employee" in data:
            employees = employee_scope(
                self.scope(Employee.objects.select_related("user")), request.user, see_all=SEE_ALL
            )
            employee = employees.filter(pk=data["employee"]).first()
            if employee is None:
                raise Http404
        else:
            employee = own_employee(request.user)
        year, month = (int(part) for part in data["month"].split("-"))
        sheet = services.timesheet(employee, date(year, month, 1))
        sheet["employee_name"] = employee.user.full_name
        return Response(TimesheetSerializer(sheet).data)
