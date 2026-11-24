"""Demo attendance (fictional): the last 10 working days before today for five OmniTeckno
employees, with a few overtime days and one incomplete day. Idempotent (one record per employee
per date, BR-23); never on a day of approved leave (BR-25), a holiday or before the hire date."""

from datetime import datetime, time, timedelta

from django.utils import timezone

from apps.employees.models import Employee
from apps.leave.calculations import company_holidays, is_working_day, work_weekdays
from apps.leave.models import LeaveRequest, LeaveStatus
from apps.recruitment.services import business_today

from .calculations import hours as calc_hours
from .models import Attendance, AttendanceStatus

DAYS_BACK = 10
# email → {days ago index (0 = the most recent working day): hours worked}; default 8.0 h.
ATTENDANCE_PEOPLE = {
    "employee@omnihr.demo": {3: 9.5},
    "brian@omnihr.demo": {1: 10.5, 6: 10.0},
    "manager@omnihr.demo": {4: 9.0},
    "peter@omnihr.demo": {0: None},  # clocked in, never clocked out → incomplete
    "lucy@omnihr.demo": {},
}


def last_working_days(company_id, count=DAYS_BACK):
    today = business_today()
    weekdays = work_weekdays()
    holidays = company_holidays(company_id, today - timedelta(days=60), today)
    days, day = [], today - timedelta(days=1)
    while len(days) < count:
        if is_working_day(day, holidays, weekdays):
            days.append(day)
        day -= timedelta(days=1)
    return days  # most recent first


def seed_attendance(company) -> int:
    tz = timezone.get_current_timezone()
    days = last_working_days(company.pk)
    created = 0
    for person, (email, special) in enumerate(ATTENDANCE_PEOPLE.items()):
        employee = Employee.objects.get(company=company, user__email=email)
        leave = LeaveRequest.objects.filter(employee=employee, status=LeaveStatus.APPROVED)
        for index, day in enumerate(days):
            if day < employee.hire_date or leave.filter(start_date__lte=day, end_date__gte=day).exists():
                continue
            if Attendance.objects.filter(employee=employee, date=day).exists():
                continue
            start = timezone.make_aware(datetime.combine(day, time(8, (person * 7 + index * 3) % 25)), tz)
            worked = special.get(index, 8.0)
            fields = {"clock_in": start, "status": AttendanceStatus.INCOMPLETE}
            if worked is not None:
                end = start + timedelta(hours=worked)
                fields.update(clock_out=end, hours=calc_hours(start, end), status=AttendanceStatus.COMPLETE)
            Attendance.objects.create(company=company, employee=employee, date=day, **fields)
            created += 1
    return created
