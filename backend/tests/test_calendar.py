"""D-08 / D-41: the work week the server really runs with. Unlike the other leave tests, these do
NOT force settings.WORK_WEEK: they check the effective configuration (base.py default or .env),
end to end through the leave day count, the timesheet and calendar/ — Friday is the weekend and
Saturday a working day. Also the .env reload rule that caused a stale Mon–Fri week."""

import os
from datetime import date

import pytest
from rest_framework.test import APIClient

from apps.attendance import filters as attendance_filters
from apps.attendance import services as attendance_services
from apps.leave import services as leave_services
from apps.leave.models import LeaveRequest
from config.settings import base

from .leave_helpers import LEAVE_REQUESTS, TIMESHEETS, client_for, hire, leave_types

pytestmark = pytest.mark.django_db

CALENDAR = "/api/v1/calendar/"
TODAY = date(2026, 11, 24)  # Tuesday


@pytest.fixture
def employee(monkeypatch):
    """Business today frozen; WORK_WEEK left as configured."""
    for module in (leave_services, attendance_services, attendance_filters):
        monkeypatch.setattr(module, "business_today", lambda: TODAY)
    types = leave_types()
    return {"employee": hire(hire_date=date(2025, 1, 1)), **types}


def test_D08_effective_work_week_is_saturday_to_thursday(settings):
    assert [c.strip().upper() for c in settings.WORK_WEEK] == ["SAT", "SUN", "MON", "TUE", "WED", "THU"]


def test_D41_calendar_endpoint_exposes_the_effective_work_week(employee):
    res = client_for(employee["employee"]).get(CALENDAR)
    assert res.status_code == 200, res.content
    assert res.data == {
        "work_week": ["SAT", "SUN", "MON", "TUE", "WED", "THU"],
        "weekend": ["FRI"],
        "work_day_hours": 8,
        "timezone": "Africa/Nairobi",
    }
    assert APIClient().get(CALENDAR).status_code == 401


def test_D41_calendar_follows_the_setting(employee, settings):
    settings.WORK_WEEK = ["MON", "TUE", "WED", "THU", "FRI"]
    data = client_for(employee["employee"]).get(CALENDAR).data
    assert (data["work_week"], data["weekend"]) == (["MON", "TUE", "WED", "THU", "FRI"], ["SAT", "SUN"])


def test_D08_friday_is_not_a_leave_day_and_saturday_is(employee):
    client = client_for(employee["employee"])
    annual = employee["annual"].pk

    def preview(start, end):
        return client.get(f"{LEAVE_REQUESTS}preview/", {"leave_type": annual, "start_date": start, "end_date": end})

    assert preview("2026-11-27", "2026-11-27").data["working_days"] == 0  # Friday
    assert preview("2026-11-28", "2026-11-28").data["working_days"] == 1  # Saturday
    assert preview("2026-11-26", "2026-11-29").data["working_days"] == 3  # Thu, (Fri), Sat, Sun
    friday = client.post(
        LEAVE_REQUESTS, {"leave_type": annual, "start_date": "2026-11-27", "end_date": "2026-11-27"}, format="json"
    )
    assert friday.status_code == 400
    assert "end_date" in friday.data["error"]["fields"]
    assert not LeaveRequest.objects.exists()


def test_D08_timesheet_fridays_are_weekend_and_saturdays_are_working_days(employee):
    res = client_for(employee["employee"]).get(TIMESHEETS, {"month": "2026-11"})
    assert res.status_code == 200, res.content
    days = {row["date"]: row for row in res.data["days"]}
    for friday in ("2026-11-06", "2026-11-13", "2026-11-20", "2026-11-27"):
        assert (days[friday]["status"], days[friday]["working_day"]) == ("weekend", False), friday
        assert days[friday]["weekday"] == "FRI"
    for weekend_day_elsewhere in ("2026-11-01", "2026-11-07", "2026-11-21", "2026-11-22"):  # Sun, Sat, Sat, Sun
        assert days[weekend_day_elsewhere]["status"] == "absent", weekend_day_elsewhere
        assert days[weekend_day_elsewhere]["working_day"] is True
    assert days["2026-11-28"]["status"] is None  # future Saturday: a working day, not yet happened
    assert days["2026-11-28"]["working_day"] is True
    # 1–23 Nov = 23 days − 3 Fridays = 20 working days, all absent (no records)
    assert res.data["totals"]["absent_days"] == 20


def test_dotenv_rereads_keys_inherited_from_the_autoreloader_parent(tmp_path, monkeypatch):
    """The bug: runserver's parent copied an old .env (Mon–Fri) into os.environ; the reloaded child
    inherited it and read_env never overrides. Keys marked as copied from .env are read again."""
    dotenv = tmp_path / ".env"
    dotenv.write_text("OMNIHR_TEST_WEEK=SAT,SUN,MON,TUE,WED,THU\n", encoding="utf-8")
    monkeypatch.setenv("OMNIHR_TEST_WEEK", "MON,TUE,WED,THU,FRI")  # stale copy from the parent
    monkeypatch.setenv("OMNIHR_DOTENV_KEYS", "OMNIHR_TEST_WEEK")
    base._load_dotenv(dotenv)
    assert os.environ["OMNIHR_TEST_WEEK"] == "SAT,SUN,MON,TUE,WED,THU"
    assert os.environ["OMNIHR_DOTENV_KEYS"] == "OMNIHR_TEST_WEEK"


def test_dotenv_never_overrides_a_real_os_variable(tmp_path, monkeypatch):
    dotenv = tmp_path / ".env"
    dotenv.write_text("OMNIHR_TEST_WEEK=SAT,SUN,MON,TUE,WED,THU\n", encoding="utf-8")
    monkeypatch.setenv("OMNIHR_TEST_WEEK", "MON,TUE,WED,THU,FRI")  # set by the OS / systemd
    monkeypatch.setenv("OMNIHR_DOTENV_KEYS", "")
    base._load_dotenv(dotenv)
    assert os.environ["OMNIHR_TEST_WEEK"] == "MON,TUE,WED,THU,FRI"
    assert os.environ["OMNIHR_DOTENV_KEYS"] == ""
