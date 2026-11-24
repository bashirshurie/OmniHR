"""Reports (X02; BR-35, D-47): live from the DB on every request, no cache.

Three layers, as everywhere (SPEC §7): tenant (`self.scope()`, TenantScopedAPIViewMixin), role
(permission class per view → 403) and object scope (HR everyone / all jobs; Hiring Manager their
team / own jobs). Employee → 403 on every report."""

from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role
from apps.accounts.permissions import HasRole
from apps.core.tenancy import TenantScopedAPIViewMixin
from apps.employees.models import Employee
from apps.leave.models import LeaveType
from apps.payroll.models import PayrollPeriod
from apps.performance.models import Review
from apps.performance.views import review_scope
from apps.recruitment.models import Job
from apps.recruitment.services import business_today

from . import services

HR, HM, PAYROLL = Role.HR_ADMIN, Role.HIRING_MANAGER, Role.PAYROLL_OFFICER
YEAR_PARAM = OpenApiParameter("year", int, description="Default: the current year (Africa/Nairobi)")
DEPARTMENT_PARAM = OpenApiParameter("department", int, description="Only this department")
REPORT_RESPONSES = {200: OpenApiResponse(description="Report JSON"), 403: OpenApiResponse(description="forbidden")}


class ReportQuerySerializer(serializers.Serializer):
    year = serializers.IntegerField(min_value=2000, max_value=2100, required=False)
    department = serializers.IntegerField(min_value=1, required=False)
    job = serializers.IntegerField(min_value=1, required=False)


class _ReportView(TenantScopedAPIViewMixin, APIView):
    def query(self) -> dict:
        body = ReportQuerySerializer(data=self.request.query_params)
        body.is_valid(raise_exception=True)
        data = dict(body.validated_data)
        data.setdefault("year", business_today().year)
        return data

    @property
    def role(self):
        return self.request.user.role

    def employees(self, department=None):
        """HR: every employee of the company; HM: their team (employees they manage)."""
        queryset = self.scope(Employee.objects.all())
        if self.role != HR:
            queryset = queryset.filter(manager__user=self.request.user)
        if department:
            queryset = queryset.filter(department_id=department)
        return queryset

    def jobs(self, department=None, job=None):
        """HR: every job of the company; HM: jobs they are hiring manager of."""
        queryset = self.scope(Job.objects.all())
        if self.role != HR:
            queryset = queryset.filter(hiring_manager=self.request.user)
        if department:
            queryset = queryset.filter(department_id=department)
        if job:
            queryset = queryset.filter(pk=job)
        return queryset

    def reviews(self):
        return review_scope(self.scope(Review.objects.all()), self.request.user)

    def periods(self):
        return self.scope(PayrollPeriod.objects.all())


@extend_schema(tags=["reports"], parameters=[YEAR_PARAM], responses=REPORT_RESPONSES)
class SummaryReportView(_ReportView):
    """GET reports/summary/ — role-aware headline numbers (HR, Hiring Manager, Payroll Officer)."""

    permission_classes = [HasRole(HR, HM, PAYROLL)]

    def get(self, request):
        year = self.query()["year"]
        if self.role == HR:
            data = services.summary_hr(
                employees=self.employees(), jobs=self.jobs(), reviews=self.reviews(), periods=self.periods(), year=year
            )
        elif self.role == HM:
            data = services.summary_manager(team=self.employees(), jobs=self.jobs(), reviews=self.reviews(), year=year)
        else:
            data = services.summary_payroll(
                employees=self.scope(Employee.objects.all()), periods=self.periods(), year=year
            )
        return Response({"role": self.role, "year": year, **data})


@extend_schema(
    tags=["reports"],
    parameters=[YEAR_PARAM, DEPARTMENT_PARAM, OpenApiParameter("job", int, description="Only this job")],
    responses=REPORT_RESPONSES,
)
class RecruitmentReportView(_ReportView):
    """GET reports/recruitment/ — funnel per stage, conversion %, median time-to-hire, per job.
    HR all jobs; Hiring Manager own jobs."""

    permission_classes = [HasRole(HR, HM)]

    def get(self, request):
        q = self.query()
        return Response(services.recruitment_report(self.jobs(q.get("department"), q.get("job")), q["year"]))


@extend_schema(tags=["reports"], parameters=[YEAR_PARAM, DEPARTMENT_PARAM], responses=REPORT_RESPONSES)
class HeadcountReportView(_ReportView):
    """GET reports/headcount/ — headcount by department and status; hires / exits per month.
    HR everyone; Hiring Manager their team."""

    permission_classes = [HasRole(HR, HM)]

    def get(self, request):
        q = self.query()
        return Response(services.headcount_report(self.employees(q.get("department")), q["year"]))


@extend_schema(tags=["reports"], parameters=[YEAR_PARAM, DEPARTMENT_PARAM], responses=REPORT_RESPONSES)
class LeaveReportView(_ReportView):
    """GET reports/leave/ — days taken / pending by leave type and by month. HR everyone; HM team."""

    permission_classes = [HasRole(HR, HM)]

    def get(self, request):
        q = self.query()
        return Response(
            services.leave_report(
                self.employees(q.get("department")),
                self.scope(LeaveType.objects.order_by("name")),
                q["year"],
                self.company_id,
            )
        )


@extend_schema(tags=["reports"], parameters=[YEAR_PARAM, DEPARTMENT_PARAM], responses=REPORT_RESPONSES)
class AttendanceReportView(_ReportView):
    """GET reports/attendance/ — hours, overtime hours, absent days per month and per department.
    HR everyone; HM team."""

    permission_classes = [HasRole(HR, HM)]

    def get(self, request):
        q = self.query()
        return Response(services.attendance_report(self.employees(q.get("department")), q["year"]))


@extend_schema(tags=["reports"], parameters=[YEAR_PARAM], responses=REPORT_RESPONSES)
class PayrollReportView(_ReportView):
    """GET reports/payroll/ — approved months: headcount, gross, tax withheld, net; YTD totals and a
    per-employee YTD table. HR Admin and Payroll Officer only."""

    permission_classes = [HasRole(HR, PAYROLL)]

    def get(self, request):
        return Response(services.payroll_report(self.periods(), self.query()["year"]))
