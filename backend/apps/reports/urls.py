from django.urls import path

from .views import (
    AttendanceReportView,
    HeadcountReportView,
    LeaveReportView,
    PayrollReportView,
    RecruitmentReportView,
    SummaryReportView,
)

urlpatterns = [
    path("reports/summary/", SummaryReportView.as_view(), name="report-summary"),
    path("reports/recruitment/", RecruitmentReportView.as_view(), name="report-recruitment"),
    path("reports/headcount/", HeadcountReportView.as_view(), name="report-headcount"),
    path("reports/leave/", LeaveReportView.as_view(), name="report-leave"),
    path("reports/attendance/", AttendanceReportView.as_view(), name="report-attendance"),
    path("reports/payroll/", PayrollReportView.as_view(), name="report-payroll"),
]
