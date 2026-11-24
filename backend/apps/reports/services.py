"""Reports (X02; BR-35, D-47). Every number is computed live from the database on each request: no
cache, no stored aggregates. Every function receives querysets that the view has already scoped
to the user's company (TenantScopedAPIViewMixin.scope) and to their role (HR all, HM team / own
jobs), so the role rules live in one place (views.py)."""

from collections import defaultdict
from datetime import date
from decimal import Decimal
from statistics import median

from django.db.models import Count, Q, Sum
from django.utils import timezone

from apps.attendance.services import timesheet
from apps.employees.models import EmployeeStatus
from apps.leave.calculations import company_holidays, count_working_days
from apps.leave.models import LeaveRequest, LeaveStatus
from apps.leave.services import month_bounds
from apps.offboarding.models import Offboarding, OffboardingStatus
from apps.payroll.models import PayrollInput, PayrollStatus
from apps.performance.models import ReviewStatus
from apps.recruitment.models import Application, ApplicationStatus, JobStatus, Offer, OfferStatus
from apps.recruitment.services import business_today

ZERO = Decimal("0")
MONEY = Decimal("0.01")
STAGES = [s.value for s in ApplicationStatus]
CURRENT_EMPLOYEE_STATUSES = (EmployeeStatus.ONBOARDING, EmployeeStatus.ACTIVE, EmployeeStatus.OFFBOARDING)


def months_of(year: int) -> list[date]:
    return [date(year, m, 1) for m in range(1, 13)]


def _month_key(day: date) -> str:
    return f"{day:%Y-%m}"


def _pct(part, whole) -> float:
    return round(part * 100 / whole, 1) if whole else 0.0


def _money(value) -> str:
    return str(Decimal(value or 0).quantize(MONEY))


def _days(value) -> str:
    return str(Decimal(value or 0).quantize(Decimal("0.1")))


# --- recruitment ---------------------------------------------------------------------------------


def _status_counts(applications) -> dict:
    counts = dict.fromkeys(STAGES, 0)
    for row in applications.values("status").annotate(n=Count("id")):
        counts[row["status"]] = row["n"]
    counts["total"] = sum(counts[s] for s in STAGES)
    return counts


def _time_to_hire(applications) -> float | None:
    """Median days from application to the accepted offer (Africa/Nairobi dates)."""
    offers = Offer.objects.filter(
        application__in=applications, status=OfferStatus.ACCEPTED, responded_at__isnull=False
    ).select_related("application")
    days = [
        (timezone.localtime(o.responded_at).date() - timezone.localtime(o.application.created_at).date()).days
        for o in offers
    ]
    return float(median(days)) if days else None


def recruitment_report(jobs, year: int) -> dict:
    """Funnel per stage (current status of each application received in `year`), conversion
    (hired ÷ applications) and time-to-hire, overall and per job."""
    applications = Application.objects.filter(job__in=jobs, created_at__year=year)
    totals = _status_counts(applications)
    rows = []
    for job in jobs.select_related("department").order_by("title", "id"):
        job_apps = applications.filter(job=job)
        counts = _status_counts(job_apps)
        rows.append(
            {
                "job": job.pk,
                "title": job.title,
                "department": job.department.name,
                "status": job.status,
                "headcount": job.headcount,
                **counts,
                "conversion_rate": _pct(counts["hired"], counts["total"]),
                "time_to_hire_days": _time_to_hire(job_apps),
            }
        )
    return {
        "year": year,
        "stages": STAGES,
        "totals": {
            **totals,
            "conversion_rate": _pct(totals["hired"], totals["total"]),
            "time_to_hire_days": _time_to_hire(applications),
        },
        "jobs": rows,
    }


# --- headcount -----------------------------------------------------------------------------------


def headcount_report(employees, year: int) -> dict:
    """Current headcount (not terminated) by department and status; hires (hire_date) and exits
    (completed offboardings by last_day) per month of `year`."""
    by_status = dict.fromkeys(EmployeeStatus.values, 0)
    for row in employees.values("status").annotate(n=Count("id")):
        by_status[row["status"]] = row["n"]
    departments = defaultdict(lambda: dict.fromkeys(CURRENT_EMPLOYEE_STATUSES, 0))
    for row in (
        employees.filter(status__in=CURRENT_EMPLOYEE_STATUSES)
        .values("department__name", "status")
        .annotate(n=Count("id"))
    ):
        departments[row["department__name"]][row["status"]] = row["n"]
    hires = defaultdict(int)
    for row in employees.filter(hire_date__year=year).values_list("hire_date", flat=True):
        hires[_month_key(row)] += 1
    exits = defaultdict(int)
    for row in Offboarding.objects.filter(
        employee__in=employees, status=OffboardingStatus.COMPLETED, last_day__year=year
    ).values_list("last_day", flat=True):
        exits[_month_key(row)] += 1
    months = [
        {"month": _month_key(m), "hires": hires[_month_key(m)], "exits": exits[_month_key(m)]} for m in months_of(year)
    ]
    return {
        "year": year,
        "headcount": sum(by_status[s] for s in CURRENT_EMPLOYEE_STATUSES),
        "by_status": by_status,
        "by_department": [
            {"department": name, **counts, "total": sum(counts.values())} for name, counts in sorted(departments.items())
        ],
        "months": months,
        "totals": {"hires": sum(hires.values()), "exits": sum(exits.values())},
    }


# --- leave ---------------------------------------------------------------------------------------


def leave_report(employees, leave_types, year: int, company_id) -> dict:
    """Days taken (approved) and pending by leave type and by month, for requests of `year`
    (a request never spans two years, D-34). Monthly days count the working days of each month."""
    requests = LeaveRequest.objects.filter(
        employee__in=employees, start_date__year=year, status__in=(LeaveStatus.APPROVED, LeaveStatus.PENDING)
    ).select_related("leave_type")
    by_type = {t.pk: {"leave_type": t.pk, "name": t.name, "taken": ZERO, "pending": ZERO} for t in leave_types}
    by_month = {_month_key(m): {"taken": ZERO, "pending": ZERO} for m in months_of(year)}
    holidays = company_holidays(company_id, date(year, 1, 1), date(year, 12, 31))
    for request in requests:
        key = "taken" if request.status == LeaveStatus.APPROVED else "pending"
        if request.leave_type_id in by_type:
            by_type[request.leave_type_id][key] += request.days
        for month in months_of(year):
            first, last = month_bounds(month)
            if request.start_date > last or request.end_date < first:
                continue
            days = count_working_days(max(request.start_date, first), min(request.end_date, last), holidays)
            by_month[_month_key(month)][key] += days
    return {
        "year": year,
        "by_type": [{**row, "taken": _days(row["taken"]), "pending": _days(row["pending"])} for row in by_type.values()],
        "months": [
            {"month": month, "taken": _days(row["taken"]), "pending": _days(row["pending"])}
            for month, row in by_month.items()
        ],
        "totals": {
            "taken": _days(sum((r["taken"] for r in by_type.values()), ZERO)),
            "pending": _days(sum((r["pending"] for r in by_type.values()), ZERO)),
        },
    }


# --- attendance ----------------------------------------------------------------------------------


def attendance_report(employees, year: int) -> dict:
    """Hours, overtime hours and absent days per month and per department. Days are classified
    exactly as in the timesheet (D-37) inside each employee's employment window (D-52); months
    after the current one are zero."""
    today = business_today()
    months = {_month_key(m): {"hours": ZERO, "overtime_hours": ZERO, "absent_days": 0} for m in months_of(year)}
    departments = defaultdict(lambda: {"hours": ZERO, "overtime_hours": ZERO, "absent_days": 0})
    employees = list(employees.select_related("department"))
    for month in months_of(year):
        first, last = month_bounds(month)
        if first > today:
            break
        for employee in employees:
            if employee.hire_date > last:
                continue
            totals = timesheet(employee, month)["totals"]
            for row in (months[_month_key(month)], departments[employee.department.name]):
                row["hours"] += totals["hours"]
                row["overtime_hours"] += totals["overtime_hours"]
                row["absent_days"] += totals["absent_days"]

    def shown(row):
        return {"hours": _money(row["hours"]), "overtime_hours": _money(row["overtime_hours"]), "absent_days": row["absent_days"]}

    return {
        "year": year,
        "months": [{"month": key, **shown(row)} for key, row in months.items()],
        "by_department": [{"department": name, **shown(row)} for name, row in sorted(departments.items())],
        "totals": shown(
            {
                "hours": sum((r["hours"] for r in months.values()), ZERO),
                "overtime_hours": sum((r["overtime_hours"] for r in months.values()), ZERO),
                "absent_days": sum(r["absent_days"] for r in months.values()),
            }
        ),
    }


# --- payroll -------------------------------------------------------------------------------------


def payroll_report(periods, year: int) -> dict:
    """Approved periods of `year` only: headcount, gross, tax withheld and net per month, year-to-date
    totals and a per-employee YTD table (from the payslip snapshot, D-42)."""
    approved = periods.filter(status=PayrollStatus.APPROVED, month__year=year).order_by("month")
    months = []
    for period in approved.annotate(
        headcount=Count("inputs"), gross=Sum("inputs__gross"), tax=Sum("inputs__tax"), net=Sum("inputs__net")
    ):
        months.append(
            {
                "month": _month_key(period.month),
                "period": period.pk,
                "headcount": period.headcount,
                "gross": _money(period.gross),
                "tax": _money(period.tax),
                "net": _money(period.net),
            }
        )
    inputs = PayrollInput.objects.filter(period__in=approved).select_related("period").order_by("period__month", "id")
    employees = {}
    for item in inputs:
        row = employees.setdefault(
            item.employee_id,
            {"employee": item.employee_id, "months": 0, "gross": ZERO, "tax": ZERO, "net": ZERO},
        )
        # Latest snapshot wins (inputs are ordered by month).
        row.update(employee_no=item.employee_no, employee_name=item.employee_name, department_name=item.department_name)
        row["months"] += 1
        row["gross"] += item.gross
        row["tax"] += item.tax
        row["net"] += item.net
    ytd = inputs.aggregate(gross=Sum("gross"), tax=Sum("tax"), net=Sum("net"))
    return {
        "year": year,
        "months": months,
        "ytd": {
            "months": len(months),
            "gross": _money(ytd["gross"]),
            "tax": _money(ytd["tax"]),
            "net": _money(ytd["net"]),
        },
        "employees": [
            {
                "employee": r["employee"],
                "employee_no": r["employee_no"],
                "employee_name": r["employee_name"],
                "department_name": r["department_name"],
                "months": r["months"],
                "gross": _money(r["gross"]),
                "tax": _money(r["tax"]),
                "net": _money(r["net"]),
            }
            for r in sorted(employees.values(), key=lambda r: (r["employee_no"], r["employee"]))
        ],
    }


# --- summary (role-aware) ------------------------------------------------------------------------


def _leave_numbers(employees, year: int) -> dict:
    today = business_today()
    requests = LeaveRequest.objects.filter(employee__in=employees)
    return {
        "pending_requests": requests.filter(status=LeaveStatus.PENDING).count(),
        "days_taken": _days(
            requests.filter(status=LeaveStatus.APPROVED, start_date__year=year).aggregate(d=Sum("days"))["d"]
        ),
        "on_leave_today": requests.filter(
            status=LeaveStatus.APPROVED, start_date__lte=today, end_date__gte=today
        ).count(),
    }


def summary_hr(*, employees, jobs, reviews, periods, year: int) -> dict:
    applications = Application.objects.filter(job__in=jobs, created_at__year=year)
    latest = periods.filter(status=PayrollStatus.APPROVED).order_by("-month").first()
    counts = dict.fromkeys(EmployeeStatus.values, 0)
    for row in employees.values("status").annotate(n=Count("id")):
        counts[row["status"]] = row["n"]
    return {
        "employees": {**counts, "headcount": sum(counts[s] for s in CURRENT_EMPLOYEE_STATUSES)},
        "recruitment": {
            "open_jobs": jobs.filter(status=JobStatus.OPEN).count(),
            "pending_job_approvals": jobs.filter(status=JobStatus.PENDING_APPROVAL).count(),
            "applications": applications.count(),
            "hired": applications.filter(status=ApplicationStatus.HIRED).count(),
        },
        "leave": _leave_numbers(employees, year),
        "offboarding": {
            "in_progress": Offboarding.objects.filter(
                employee__in=employees, status=OffboardingStatus.INITIATED
            ).count(),
        },
        "reviews": _review_numbers(reviews),
        "payroll": {
            "latest_approved_month": _month_key(latest.month) if latest else None,
            "latest_approved_net": _money(latest.inputs.aggregate(n=Sum("net"))["n"]) if latest else None,
        },
    }


def _review_numbers(reviews) -> dict:
    return {
        "draft": reviews.filter(status=ReviewStatus.DRAFT).count(),
        "awaiting_acknowledgement": reviews.filter(status=ReviewStatus.SUBMITTED).count(),
        "acknowledged": reviews.filter(status=ReviewStatus.ACKNOWLEDGED).count(),
    }


def summary_manager(*, team, jobs, reviews, year: int) -> dict:
    applications = Application.objects.filter(job__in=jobs, created_at__year=year)
    return {
        "team": {"headcount": team.filter(status__in=CURRENT_EMPLOYEE_STATUSES).count()},
        "recruitment": {
            "open_jobs": jobs.filter(status=JobStatus.OPEN).count(),
            "applications": applications.count(),
            "in_pipeline": applications.filter(
                status__in=(ApplicationStatus.APPLIED, ApplicationStatus.SCREENING, ApplicationStatus.INTERVIEW, ApplicationStatus.OFFERED)
            ).count(),
            "hired": applications.filter(status=ApplicationStatus.HIRED).count(),
        },
        "leave": _leave_numbers(team, year),
        "reviews": _review_numbers(reviews),
    }


def summary_payroll(*, employees, periods, year: int) -> dict:
    approved = PayrollInput.objects.filter(period__in=periods.filter(status=PayrollStatus.APPROVED, month__year=year))
    ytd = approved.aggregate(gross=Sum("gross"), tax=Sum("tax"), net=Sum("net"))
    latest = periods.order_by("-month").first()
    return {
        "employees": {"headcount": employees.filter(status__in=CURRENT_EMPLOYEE_STATUSES).count()},
        "payroll": {
            "latest_month": _month_key(latest.month) if latest else None,
            "latest_status": latest.status if latest else None,
            "open_periods": periods.filter(~Q(status=PayrollStatus.APPROVED)).count(),
            "approved_periods": periods.filter(status=PayrollStatus.APPROVED, month__year=year).count(),
            "ytd_gross": _money(ytd["gross"]),
            "ytd_tax": _money(ytd["tax"]),
            "ytd_net": _money(ytd["net"]),
        },
    }

