from django.db.models import Q
from django.http import Http404
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role
from apps.accounts.permissions import IsHRAdmin
from apps.core.tenancy import TenantScopedAPIViewMixin, TenantScopedViewSetMixin
from apps.core.utils import client_ip

from . import services
from .filters import EmployeeFilter, OnboardingTaskFilter
from .models import Employee, OnboardingTask
from .serializers import (
    EmployeeCreatedSerializer,
    EmployeeCreateSerializer,
    EmployeeSerializer,
    EmployeeUpdateSerializer,
    OnboardingTaskReopenSerializer,
    OnboardingTaskSerializer,
)

EMPLOYEE_SELECT = ("user", "department", "manager__user", "offer__application")


def employee_scope(queryset, user, *, prefix: str = "", see_all=(Role.HR_ADMIN, Role.PAYROLL_OFFICER)):
    """Object scope inside the user's company (SPEC §7, D-32): roles in `see_all` see everyone;
    a Hiring Manager sees their team (employees they manage) and themself; anyone else only
    themself. `prefix` reaches Employee through a relation (e.g. "employee__")."""
    if user.role in see_all:
        return queryset
    own = Q(**{f"{prefix}user": user})
    if user.role == Role.HIRING_MANAGER:
        return queryset.filter(own | Q(**{f"{prefix}manager__user": user}))
    return queryset.filter(own)


@extend_schema(tags=["employees"])
class EmployeeViewSet(
    TenantScopedViewSetMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Employees (F07). HR: everyone, create + PATCH (D-29). Payroll Officer: read everyone.
    Hiring Manager: read team ∪ self. Employee: self. Any user may PATCH phone/address on their
    own record (D-32). Out of scope → 404; in scope but not allowed → 403. No DELETE (D-27)."""

    queryset = Employee.objects.select_related(*EMPLOYEE_SELECT)
    serializer_class = EmployeeSerializer
    filterset_class = EmployeeFilter
    search_fields = ["user__full_name", "user__email", "employee_no"]
    ordering_fields = ["employee_no", "hire_date", "created_at", "user__full_name"]
    ordering = ["employee_no", "id"]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_permissions(self):
        if self.action == "create":
            return [IsHRAdmin()]
        return super().get_permissions()

    def get_queryset(self):
        queryset = services.with_onboarding_counts(super().get_queryset())
        return employee_scope(queryset, self.request.user)

    def _detail(self, employee, serializer_class=EmployeeSerializer, **extra):
        fresh = self.get_queryset().get(pk=employee.pk)
        data = serializer_class(fresh, context=self.get_serializer_context()).data
        return {**data, **extra}

    @extend_schema(
        request=EmployeeCreateSerializer,
        responses={
            201: EmployeeCreatedSerializer,
            409: OpenApiResponse(description="email_in_use"),
        },
    )
    def create(self, request, *args, **kwargs):
        """Create User + Employee + onboarding checklist. The temporary password is in this
        response only (never stored in plain text, logged or audited — BR-36)."""
        serializer = EmployeeCreateSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        employee, temp_password = services.create_employee(
            self.company, **serializer.validated_data, actor=request.user, ip=client_ip(request)
        )
        body = self._detail(employee, EmployeeCreatedSerializer, temp_password=temp_password)
        return Response(body, status=status.HTTP_201_CREATED)

    @extend_schema(request=EmployeeUpdateSerializer, responses=EmployeeSerializer)
    def partial_update(self, request, *args, **kwargs):
        employee = self.get_object()
        if not services.editable_fields_for(request.user, employee):
            raise PermissionDenied("You cannot edit this employee.", code="forbidden")
        serializer = EmployeeUpdateSerializer(
            employee, data=request.data, partial=True, context=self.get_serializer_context()
        )
        serializer.is_valid(raise_exception=True)
        updated = services.update_employee(
            employee=employee,
            actor=request.user,
            data=serializer.validated_data,
            ip=client_ip(request),
        )
        return Response(self._detail(updated))


@extend_schema(tags=["me"], responses={200: EmployeeSerializer, 404: OpenApiResponse()})
class MyEmployeeView(TenantScopedAPIViewMixin, APIView):
    """GET me/employee/ — the caller's own Employee record (any role, D-12); 404 if none."""

    def get(self, request):
        queryset = services.with_onboarding_counts(
            self.scope(Employee.objects.select_related(*EMPLOYEE_SELECT).filter(user=request.user))
        )
        employee = queryset.first()
        if employee is None:
            raise Http404
        return Response(EmployeeSerializer(employee, context={"request": request}).data)


@extend_schema(tags=["onboarding"])
class OnboardingTaskViewSet(TenantScopedViewSetMixin, viewsets.ReadOnlyModelViewSet):
    """Onboarding checklist (F06). HR: all; Hiring Manager: team ∪ self; every other role
    (Employee, Payroll Officer): own tasks only (D-32), others → 404. Complete: by owner_role
    (403 otherwise); the last required task makes the employee active (BR-15)."""

    queryset = OnboardingTask.objects.select_related(
        "employee__user", "employee__manager", "completed_by"
    )
    serializer_class = OnboardingTaskSerializer
    filterset_class = OnboardingTaskFilter
    search_fields = ["title", "employee__user__full_name", "employee__employee_no"]
    ordering_fields = ["due_date", "created_at", "completed_at"]
    ordering = ["employee_id", "due_date", "id"]

    def get_queryset(self):
        return employee_scope(
            super().get_queryset(), self.request.user, prefix="employee__", see_all=(Role.HR_ADMIN,)
        )

    @extend_schema(
        request=None,
        responses={
            200: OnboardingTaskSerializer,
            403: OpenApiResponse(description="forbidden (owner_role)"),
            409: OpenApiResponse(description="invalid_transition (already completed)"),
        },
    )
    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        task = services.complete_task(
            task=self.get_object(), actor=request.user, ip=client_ip(request)
        )
        fresh = self.get_queryset().get(pk=task.pk)
        return Response(self.get_serializer(fresh).data)

    @extend_schema(
        request=OnboardingTaskReopenSerializer,
        responses={
            200: OnboardingTaskSerializer,
            400: OpenApiResponse(description="reason missing or shorter than 5 characters"),
            403: OpenApiResponse(description="forbidden (HR Admin only)"),
            409: OpenApiResponse(description="task_not_completed, employee_not_eligible (terminated)"),
        },
    )
    @action(detail=True, methods=["post"])
    def reopen(self, request, pk=None):
        """D-58: HR re-opens a completed task (reason required, kept in the audit log)."""
        task = self.get_object()
        if request.user.role != Role.HR_ADMIN:
            raise PermissionDenied("Only HR can re-open an onboarding task.")
        body = OnboardingTaskReopenSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        task = services.reopen_task(
            task=task, actor=request.user, reason=body.validated_data["reason"], ip=client_ip(request)
        )
        fresh = self.get_queryset().get(pk=task.pk)
        return Response(self.get_serializer(fresh).data)
