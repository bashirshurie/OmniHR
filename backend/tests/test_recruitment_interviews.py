"""F03 scoring + F04 interviews: BR-07, BR-08, BR-33 (ownership), BR-37 (tenant), D-18, D-19.
T-07, T-08, T-09, T-39, T-40; reschedule (D-57, T-41)."""

from datetime import datetime, timedelta

import pytest
from django.utils import timezone

from apps.accounts.models import Role
from apps.audit.models import AuditLog
from apps.recruitment.models import ApplicationStatus, CandidateScore, Interview, InterviewStatus

from .factories import (
    ApplicationFactory,
    CompanyFactory,
    InterviewFactory,
    JobFactory,
    UserFactory,
)

pytestmark = pytest.mark.django_db

APPLICATIONS = "/api/v1/applications/"
INTERVIEWS = "/api/v1/interviews/"


def scores_url(application):
    return f"{APPLICATIONS}{application.pk}/scores/"


def score(skills=4, experience=3, culture=5, **extra):
    return {"skills": skills, "experience": experience, "culture": culture, **extra}


def in_hours(hours):
    return timezone.now() + timedelta(hours=hours)


def schedule(client, application, interviewer, when=None, **extra):
    data = {
        "application": application.pk,
        "interviewer": interviewer.pk,
        "scheduled_at": (when or in_hours(24)).isoformat(),
        "duration_min": 60,
        **extra,
    }
    return client.post(INTERVIEWS, data, format="json")


@pytest.fixture
def hr(auth_client):
    return auth_client(Role.HR_ADMIN)


@pytest.fixture
def hm(auth_client):
    """(client, user) of a hiring manager and an application to their job, in screening."""
    client, user = auth_client(Role.HIRING_MANAGER)
    return client, user


def own_application(hm_user, status=ApplicationStatus.SCREENING, **job_kwargs):
    job = JobFactory(hiring_manager=hm_user, **job_kwargs)
    return ApplicationFactory(job=job, status=status)


# --- scoring (F03, BR-07) ----------------------------------------------------------------------------


def test_T07_score_out_of_range_is_400_field_error(hr):
    client, _ = hr
    application = ApplicationFactory(status=ApplicationStatus.SCREENING)
    for bad in (6, 0):
        res = client.post(scores_url(application), score(skills=bad), format="json")
        assert res.status_code == 400, res.content
        assert res.data["error"]["code"] == "validation_error"
        assert "skills" in res.data["error"]["fields"]
    assert not CandidateScore.objects.exists()


def test_T07_second_score_by_same_scorer_updates(hr):
    client, user = hr
    application = ApplicationFactory(status=ApplicationStatus.SCREENING)

    first = client.post(scores_url(application), score(), format="json")
    assert first.status_code == 201, first.content
    second = client.post(scores_url(application), score(2, 2, 2, comment="Revised"), format="json")
    assert second.status_code == 200, second.content
    assert second.data["id"] == first.data["id"]

    stored = CandidateScore.objects.get()
    assert (stored.skills, stored.experience, stored.culture, stored.comment) == (2, 2, 2, "Revised")
    assert stored.scorer == user
    actions = list(AuditLog.objects.filter(entity="CandidateScore").values_list("action", flat=True))
    assert sorted(actions) == ["score.created", "score.updated"]


def test_scores_list_and_average_in_application_detail_and_list(hr, hm):
    hr_client, _ = hr
    hm_client, hm_user = hm
    application = own_application(hm_user, status=ApplicationStatus.INTERVIEW)
    assert hr_client.post(scores_url(application), score(4, 4, 5), format="json").status_code == 201
    assert hm_client.post(scores_url(application), score(3, 3, 3), format="json").status_code == 201

    listed = hr_client.get(scores_url(application))
    assert listed.status_code == 200
    assert len(listed.data) == 2
    assert {str(row["average"]) for row in listed.data} == {"4.33", "3.00"}
    assert b'"average":4.33' in listed.content  # rendered as a JSON number

    detail = hr_client.get(f"{APPLICATIONS}{application.pk}/")
    # (4+4+5+3+3+3) / 6 = 3.666… → 3.67 (ROUND_HALF_UP)
    assert str(detail.data["average_score"]) == "3.67"
    assert len(detail.data["scores"]) == 2
    assert detail.data["interviews"] == [] and detail.data["offer"] is None

    row = next(r for r in hr_client.get(APPLICATIONS).data["results"] if r["id"] == application.pk)
    assert str(row["average_score"]) == "3.67"
    assert "scores" not in row


def test_unscored_application_has_null_average(hr):
    client, _ = hr
    application = ApplicationFactory()
    assert client.get(f"{APPLICATIONS}{application.pk}/").data["average_score"] is None


@pytest.mark.parametrize(
    "status",
    [ApplicationStatus.APPLIED, ApplicationStatus.OFFERED, ApplicationStatus.HIRED, ApplicationStatus.REJECTED],
)
def test_scoring_outside_screening_or_interview_is_invalid_stage(hr, status):
    client, _ = hr
    application = ApplicationFactory(status=status)
    res = client.post(scores_url(application), score(), format="json")
    assert res.status_code == 409
    assert res.data["error"]["code"] == "invalid_stage"


def test_hiring_manager_scores_only_own_jobs_applications(hm):
    client, user = hm
    own = own_application(user)
    other = ApplicationFactory(status=ApplicationStatus.SCREENING)
    assert client.post(scores_url(own), score(), format="json").status_code == 201
    assert client.post(scores_url(other), score(), format="json").status_code == 404
    assert client.get(scores_url(other)).status_code == 404


@pytest.mark.parametrize("role", [Role.EMPLOYEE, Role.PAYROLL_OFFICER])
def test_other_roles_cannot_score(auth_client, role):
    client, _ = auth_client(role)
    application = ApplicationFactory(status=ApplicationStatus.SCREENING)
    assert client.post(scores_url(application), score(), format="json").status_code == 403


def test_T39_scores_of_another_company_are_404(auth_client):
    horizon = CompanyFactory(slug="horizon", name="Horizon Logistics")
    client, _ = auth_client(Role.HR_ADMIN, company=horizon)
    omni_application = ApplicationFactory(status=ApplicationStatus.SCREENING)
    assert client.get(scores_url(omni_application)).status_code == 404
    assert client.post(scores_url(omni_application), score(), format="json").status_code == 404


# --- scheduling (F04, BR-08) -------------------------------------------------------------------------


def test_T09_scheduling_moves_screening_application_to_interview(hm):
    client, user = hm
    application = own_application(user)

    res = schedule(client, application, user, mode="onsite", location="Room 2")
    assert res.status_code == 201, res.content
    assert res.data["status"] == "scheduled"
    assert res.data["candidate_name"] == application.candidate.full_name
    application.refresh_from_db()
    assert application.status == ApplicationStatus.INTERVIEW
    assert AuditLog.objects.filter(entity="Interview", action="interview.scheduled").count() == 1
    assert AuditLog.objects.filter(
        entity="Application", entity_id=str(application.pk), action="application.interview"
    ).exists()


def test_second_interview_keeps_application_in_interview(hr):
    client, _ = hr
    application = ApplicationFactory(status=ApplicationStatus.INTERVIEW)
    interviewer = application.job.hiring_manager
    assert schedule(client, application, interviewer).status_code == 201
    application.refresh_from_db()
    assert application.status == ApplicationStatus.INTERVIEW


def test_T08_interviewer_double_booked_is_409(hr):
    client, _ = hr
    first = ApplicationFactory(status=ApplicationStatus.SCREENING)
    second = ApplicationFactory(status=ApplicationStatus.SCREENING, job=first.job)
    interviewer = first.job.hiring_manager
    start = in_hours(24)

    assert schedule(client, first, interviewer, when=start).status_code == 201
    res = schedule(client, second, interviewer, when=start + timedelta(minutes=30))
    assert res.status_code == 409
    assert res.data["error"]["code"] == "interviewer_conflict"
    assert "scheduled_at" in res.data["error"]["fields"]
    # earlier start that runs into the existing interview
    assert schedule(client, second, interviewer, when=start - timedelta(minutes=30)).status_code == 409
    second.refresh_from_db()
    assert second.status == ApplicationStatus.SCREENING  # nothing changed
    assert Interview.objects.count() == 1


def test_back_to_back_interviews_do_not_overlap(hr):
    client, _ = hr
    first = ApplicationFactory(status=ApplicationStatus.SCREENING)
    second = ApplicationFactory(status=ApplicationStatus.SCREENING, job=first.job)
    interviewer = first.job.hiring_manager
    start = in_hours(24)
    assert schedule(client, first, interviewer, when=start).status_code == 201
    assert schedule(client, second, interviewer, when=start + timedelta(minutes=60)).status_code == 201


@pytest.mark.parametrize("status", [InterviewStatus.CANCELLED, InterviewStatus.NO_SHOW, InterviewStatus.COMPLETED])
def test_D19_only_scheduled_interviews_block_the_slot(hr, status):
    client, _ = hr
    existing = InterviewFactory(status=status)
    other = ApplicationFactory(status=ApplicationStatus.SCREENING, job=existing.application.job)
    res = schedule(client, other, existing.interviewer, when=existing.scheduled_at)
    assert res.status_code == 201, res.content


def test_scheduling_in_the_past_is_a_field_error(hr):
    client, _ = hr
    application = ApplicationFactory(status=ApplicationStatus.SCREENING)
    res = schedule(client, application, application.job.hiring_manager, when=in_hours(-1))
    assert res.status_code == 400
    assert "scheduled_at" in res.data["error"]["fields"]


@pytest.mark.parametrize("status", [ApplicationStatus.APPLIED, ApplicationStatus.OFFERED, ApplicationStatus.REJECTED])
def test_scheduling_outside_screening_or_interview_is_invalid_stage(hr, status):
    client, _ = hr
    application = ApplicationFactory(status=status)
    res = schedule(client, application, application.job.hiring_manager)
    assert res.status_code == 409
    assert res.data["error"]["code"] == "invalid_stage"


@pytest.mark.parametrize("role", [Role.EMPLOYEE, Role.PAYROLL_OFFICER])
def test_D18_interviewer_must_be_hr_or_hiring_manager(hr, role):
    client, _ = hr
    application = ApplicationFactory(status=ApplicationStatus.SCREENING)
    employee = UserFactory(role=role)
    res = schedule(client, application, employee)
    assert res.status_code == 400
    assert "interviewer" in res.data["error"]["fields"]


def test_D18_inactive_interviewer_is_rejected(hr):
    client, _ = hr
    application = ApplicationFactory(status=ApplicationStatus.SCREENING)
    inactive = UserFactory(role=Role.HIRING_MANAGER, is_active=False)
    assert schedule(client, application, inactive).status_code == 400


def test_T40_interviewer_from_another_company_is_400(hr):
    client, _ = hr
    horizon = CompanyFactory(slug="horizon", name="Horizon Logistics")
    outsider = UserFactory(company=horizon, role=Role.HR_ADMIN)
    application = ApplicationFactory(status=ApplicationStatus.SCREENING)
    res = schedule(client, application, outsider)
    assert res.status_code == 400
    assert "interviewer" in res.data["error"]["fields"]
    assert not Interview.objects.exists()


def test_T40_application_from_another_company_is_400(auth_client):
    horizon = CompanyFactory(slug="horizon", name="Horizon Logistics")
    client, horizon_hr = auth_client(Role.HR_ADMIN, company=horizon)
    omni_application = ApplicationFactory(status=ApplicationStatus.SCREENING)
    res = schedule(client, omni_application, horizon_hr)
    assert res.status_code == 400
    assert "application" in res.data["error"]["fields"]


def test_hiring_manager_cannot_schedule_for_another_managers_job(hm):
    client, user = hm
    other = ApplicationFactory(status=ApplicationStatus.SCREENING)
    res = schedule(client, other, user)
    assert res.status_code == 400
    assert "application" in res.data["error"]["fields"]


# --- board: visibility, filters, actions ---------------------------------------------------------------


def test_hiring_manager_sees_own_jobs_and_own_interviewer_slots_only(hm):
    client, user = hm
    own_job = InterviewFactory(application=own_application(user, status=ApplicationStatus.INTERVIEW))
    as_interviewer = InterviewFactory(interviewer=user)
    hidden = InterviewFactory()

    ids = {row["id"] for row in client.get(INTERVIEWS).data["results"]}
    assert ids == {own_job.pk, as_interviewer.pk}
    assert client.get(f"{INTERVIEWS}{hidden.pk}/").status_code == 404


def test_interview_filters(hr):
    client, _ = hr
    today = timezone.localdate()
    tomorrow = InterviewFactory(scheduled_at=in_hours(24))
    later = InterviewFactory(scheduled_at=in_hours(24 * 5))
    done = InterviewFactory(status=InterviewStatus.COMPLETED, scheduled_at=in_hours(24 * 5 + 2))

    def ids(**params):
        return {row["id"] for row in client.get(INTERVIEWS, params).data["results"]}

    assert ids(interviewer=tomorrow.interviewer_id) == {tomorrow.pk}
    assert ids(status="completed") == {done.pk}
    end_of_tomorrow = (timezone.localtime(tomorrow.scheduled_at)).date()
    assert ids(date_to=end_of_tomorrow.isoformat()) == {tomorrow.pk}
    assert ids(date_from=(today + timedelta(days=3)).isoformat()) == {later.pk, done.pk}
    assert ids(job=later.application.job_id) == {later.pk}


def test_complete_requires_feedback_and_rating(hr):
    client, _ = hr
    interview = InterviewFactory(scheduled_at=in_hours(-1))
    url = f"{INTERVIEWS}{interview.pk}/complete/"
    res = client.post(url, {}, format="json")
    assert res.status_code == 400
    assert {"feedback", "rating"} <= set(res.data["error"]["fields"])
    assert client.post(url, {"feedback": "Good", "rating": 6}, format="json").status_code == 400

    res = client.post(url, {"feedback": "Good fit", "rating": 4}, format="json")
    assert res.status_code == 200, res.content
    assert (res.data["status"], res.data["feedback"], res.data["rating"]) == ("completed", "Good fit", 4)
    again = client.post(url, {"feedback": "x", "rating": 3}, format="json")
    assert again.status_code == 409
    assert again.data["error"]["code"] == "invalid_transition"


def test_interviewer_who_is_not_job_owner_can_complete_but_not_cancel_or_edit(hm):
    client, user = hm
    interview = InterviewFactory(interviewer=user, scheduled_at=in_hours(-1))
    assert client.post(f"{INTERVIEWS}{interview.pk}/cancel/").status_code == 403
    assert client.patch(f"{INTERVIEWS}{interview.pk}/", {"location": "x"}, format="json").status_code == 403
    assert client.delete(f"{INTERVIEWS}{interview.pk}/").status_code == 403
    res = client.post(f"{INTERVIEWS}{interview.pk}/complete/", {"feedback": "ok", "rating": 3}, format="json")
    assert res.status_code == 200


def test_cancel_and_no_show(hr):
    client, _ = hr
    first, second = InterviewFactory(), InterviewFactory(scheduled_at=in_hours(-1))
    assert client.post(f"{INTERVIEWS}{first.pk}/cancel/").data["status"] == "cancelled"
    assert client.post(f"{INTERVIEWS}{second.pk}/no_show/").data["status"] == "no_show"
    res = client.post(f"{INTERVIEWS}{first.pk}/no_show/")
    assert res.status_code == 409
    assert res.data["error"]["code"] == "invalid_transition"  # cancelled, not "not started"


# --- D-26: complete / no_show only once the interview has started ------------------------------------


@pytest.mark.parametrize(
    "action, body",
    [("complete", {"feedback": "Good fit", "rating": 4}), ("no_show", {})],
)
def test_D26_complete_and_no_show_before_start_are_409(hr, action, body):
    client, _ = hr
    interview = InterviewFactory(scheduled_at=in_hours(2))
    res = client.post(f"{INTERVIEWS}{interview.pk}/{action}/", body, format="json")
    assert res.status_code == 409
    assert res.data["error"]["code"] == "interview_not_started"
    interview.refresh_from_db()
    assert interview.status == InterviewStatus.SCHEDULED
    assert not AuditLog.objects.filter(entity="Interview", entity_id=str(interview.pk)).exists()


@pytest.mark.parametrize(
    "action, body, status",
    [("complete", {"feedback": "Good fit", "rating": 4}, "completed"), ("no_show", {}, "no_show")],
)
def test_D26_complete_and_no_show_after_start_are_ok(hr, action, body, status):
    client, _ = hr
    interview = InterviewFactory(scheduled_at=in_hours(-1))
    res = client.post(f"{INTERVIEWS}{interview.pk}/{action}/", body, format="json")
    assert res.status_code == 200, res.content
    assert res.data["status"] == status


def test_D26_cancel_before_start_is_ok(hr):
    client, _ = hr
    interview = InterviewFactory(scheduled_at=in_hours(2))
    res = client.post(f"{INTERVIEWS}{interview.pk}/cancel/")
    assert res.status_code == 200
    assert res.data["status"] == "cancelled"


def test_reschedule_checks_time_and_overlap(hr):
    client, _ = hr
    first = InterviewFactory(scheduled_at=in_hours(24))
    second = InterviewFactory(
        scheduled_at=in_hours(30), interviewer=first.interviewer, application__job=first.application.job
    )
    url = f"{INTERVIEWS}{second.pk}/"
    res = client.patch(url, {"scheduled_at": first.scheduled_at.isoformat()}, format="json")
    assert res.status_code == 409
    assert res.data["error"]["code"] == "interviewer_conflict"
    assert client.patch(url, {"scheduled_at": in_hours(-2).isoformat()}, format="json").status_code == 400

    # changing only the duration of itself is not a conflict with itself
    res = client.patch(url, {"duration_min": 90, "location": "Room 4"}, format="json")
    assert res.status_code == 200, res.content
    assert (res.data["duration_min"], res.data["location"]) == (90, "Room 4")
    # status and the application are not writable
    other_app = ApplicationFactory(status=ApplicationStatus.SCREENING)
    res = client.patch(url, {"status": "completed", "application": other_app.pk}, format="json")
    second.refresh_from_db()
    assert second.status == InterviewStatus.SCHEDULED
    assert second.application_id != other_app.pk


@pytest.mark.parametrize(
    "status", [InterviewStatus.COMPLETED, InterviewStatus.CANCELLED, InterviewStatus.NO_SHOW]
)
def test_D57_only_scheduled_interviews_can_be_edited_or_deleted(hr, status):
    client, _ = hr
    done = InterviewFactory(status=status)
    res = client.patch(f"{INTERVIEWS}{done.pk}/", {"scheduled_at": in_hours(48).isoformat()}, format="json")
    assert res.status_code == 409
    assert res.data["error"]["code"] == "interview_not_editable"
    res = client.delete(f"{INTERVIEWS}{done.pk}/")
    assert res.status_code == 409
    assert res.data["error"]["code"] == "interview_not_editable"
    assert not AuditLog.objects.filter(action="interview.updated", entity_id=str(done.pk)).exists()


def test_deleting_a_scheduled_interview(hr):
    client, _ = hr

    scheduled = InterviewFactory()
    assert client.delete(f"{INTERVIEWS}{scheduled.pk}/").status_code == 204
    assert not Interview.objects.filter(pk=scheduled.pk).exists()
    assert AuditLog.objects.filter(action="interview.deleted", entity_id=str(scheduled.pk)).exists()


@pytest.mark.parametrize("role", [Role.EMPLOYEE, Role.PAYROLL_OFFICER])
def test_other_roles_get_403_on_interviews(auth_client, role):
    client, _ = auth_client(role)
    assert client.get(INTERVIEWS).status_code == 403


def test_T39_other_company_interviews_are_invisible_and_404(auth_client):
    horizon = CompanyFactory(slug="horizon", name="Horizon Logistics")
    client, _ = auth_client(Role.HR_ADMIN, company=horizon)
    omni = InterviewFactory()
    assert client.get(INTERVIEWS).data["count"] == 0
    for method, url, body in [
        ("get", f"{INTERVIEWS}{omni.pk}/", None),
        ("patch", f"{INTERVIEWS}{omni.pk}/", {"location": "x"}),
        ("delete", f"{INTERVIEWS}{omni.pk}/", None),
        ("post", f"{INTERVIEWS}{omni.pk}/cancel/", None),
        ("post", f"{INTERVIEWS}{omni.pk}/complete/", {"feedback": "x", "rating": 3}),
    ]:
        res = getattr(client, method)(url, body, format="json")
        assert res.status_code == 404, (method, url)


# --- reschedule / edit (D-57, T-41) ------------------------------------------------------------------


def test_T41_reschedule_moves_time_audits_and_shows_on_application_timeline(hr):
    client, user = hr
    interview = InterviewFactory(scheduled_at=in_hours(24), location="Room 1")
    other = UserFactory(role=Role.HR_ADMIN)
    old_at = interview.scheduled_at
    new_at = in_hours(72).replace(microsecond=0)
    res = client.patch(
        f"{INTERVIEWS}{interview.pk}/",
        {
            "scheduled_at": new_at.isoformat(),
            "duration_min": 45,
            "mode": "onsite",
            "location": "Room 7",
            "interviewer": other.pk,
        },
        format="json",
    )
    assert res.status_code == 200, res.content
    interview.refresh_from_db()
    assert interview.scheduled_at == new_at
    assert (interview.duration_min, interview.mode, interview.location) == (45, "onsite", "Room 7")
    assert interview.interviewer == other
    assert interview.status == InterviewStatus.SCHEDULED

    entry = AuditLog.objects.get(action="interview.updated", entity_id=str(interview.pk))
    assert entry.actor == user
    assert set(entry.changes) == {"scheduled_at", "duration_min", "mode", "location", "interviewer"}

    detail = client.get(f"{APPLICATIONS}{interview.application_id}/").data
    [change] = detail["interview_history"]
    assert change["interview"] == interview.pk
    assert change["actor_name"] == user.full_name
    assert change["changed"] == ["duration_min", "interviewer", "location", "mode", "scheduled_at"]
    before, after = change["scheduled_at"]
    assert datetime.fromisoformat(before) == old_at
    assert datetime.fromisoformat(after) == new_at


def test_edit_without_time_change_has_no_reschedule_in_history(hr):
    client, _ = hr
    interview = InterviewFactory()
    assert client.patch(f"{INTERVIEWS}{interview.pk}/", {"location": "Room 9"}, format="json").status_code == 200
    [change] = client.get(f"{APPLICATIONS}{interview.application_id}/").data["interview_history"]
    assert change["scheduled_at"] is None
    assert change["changed"] == ["location"]


def test_patch_with_unchanged_values_writes_no_audit(hr):
    client, _ = hr
    interview = InterviewFactory(location="Room 1")
    res = client.patch(f"{INTERVIEWS}{interview.pk}/", {"location": "Room 1"}, format="json")
    assert res.status_code == 200
    assert not AuditLog.objects.filter(action="interview.updated").exists()


def test_hiring_manager_reschedules_interviews_of_own_job(hm):
    client, user = hm
    interview = InterviewFactory(application=own_application(user, status=ApplicationStatus.INTERVIEW))
    res = client.patch(f"{INTERVIEWS}{interview.pk}/", {"scheduled_at": in_hours(50).isoformat()}, format="json")
    assert res.status_code == 200, res.content


def test_hiring_manager_cannot_reschedule_another_managers_interview(hm):
    client, user = hm
    # The HM is only the interviewer here → visible, but not theirs to manage (403).
    interview = InterviewFactory(interviewer=user)
    res = client.patch(f"{INTERVIEWS}{interview.pk}/", {"scheduled_at": in_hours(50).isoformat()}, format="json")
    assert res.status_code == 403
    # Not their job and not the interviewer → out of scope (404).
    hidden = InterviewFactory()
    res = client.patch(f"{INTERVIEWS}{hidden.pk}/", {"scheduled_at": in_hours(50).isoformat()}, format="json")
    assert res.status_code == 404


@pytest.mark.parametrize("role", [Role.EMPLOYEE, Role.PAYROLL_OFFICER])
def test_other_roles_cannot_reschedule(auth_client, role):
    client, _ = auth_client(role)
    interview = InterviewFactory()
    res = client.patch(f"{INTERVIEWS}{interview.pk}/", {"scheduled_at": in_hours(50).isoformat()}, format="json")
    assert res.status_code == 403


@pytest.mark.parametrize(
    "body, field",
    [
        ({"scheduled_at": "past"}, "scheduled_at"),
        ({"duration_min": 0}, "duration_min"),  # end must be after start
        ({"duration_min": 481}, "duration_min"),
        ({"mode": "carrier-pigeon"}, "mode"),
    ],
)
def test_reschedule_validation_is_a_field_error(hr, body, field):
    client, _ = hr
    interview = InterviewFactory()
    if body.get("scheduled_at") == "past":
        body = {"scheduled_at": in_hours(-1).isoformat()}
    res = client.patch(f"{INTERVIEWS}{interview.pk}/", body, format="json")
    assert res.status_code == 400
    assert field in res.data["error"]["fields"]
    assert not AuditLog.objects.filter(action="interview.updated").exists()


def test_reschedule_to_an_interviewer_of_another_company_is_400(hr):
    client, _ = hr
    interview = InterviewFactory()
    foreign = UserFactory(role=Role.HR_ADMIN, company=CompanyFactory(slug="horizon", name="Horizon"))
    res = client.patch(f"{INTERVIEWS}{interview.pk}/", {"interviewer": foreign.pk}, format="json")
    assert res.status_code == 400
    assert "interviewer" in res.data["error"]["fields"]


@pytest.mark.parametrize("role", [Role.EMPLOYEE, Role.PAYROLL_OFFICER])
def test_reschedule_to_a_non_interviewer_role_is_400(hr, role):
    client, _ = hr
    interview = InterviewFactory()
    res = client.patch(f"{INTERVIEWS}{interview.pk}/", {"interviewer": UserFactory(role=role).pk}, format="json")
    assert res.status_code == 400
    assert "interviewer" in res.data["error"]["fields"]


def test_reschedule_when_application_left_the_interview_stage_is_409(hr):
    client, _ = hr
    interview = InterviewFactory(application__status=ApplicationStatus.REJECTED)
    res = client.patch(f"{INTERVIEWS}{interview.pk}/", {"scheduled_at": in_hours(50).isoformat()}, format="json")
    assert res.status_code == 409
    assert res.data["error"]["code"] == "invalid_stage"
