"""S5-a — performance reviews (F11): BR-31, BR-33, BR-36, BR-37, D-49; T-29, T-39, T-40.
org (leave_helpers): hr manages m1, m2, payroll; m1 manages e1; m2 manages e2."""

from decimal import Decimal

import pytest

from apps.accounts.models import Role
from apps.audit.models import AuditLog
from apps.performance import services
from apps.performance.calculations import overall_rating
from apps.performance.models import Review, ReviewStatus

from .factories import CompanyFactory
from .leave_helpers import client_for, frozen_calendar, hire, org  # noqa: F401 (fixtures)

pytestmark = pytest.mark.django_db

REVIEWS = "/api/v1/reviews/"
RATINGS = {"quality": 4, "delivery": 5, "teamwork": 3, "communication": 4}


def payload(employee, period="2026-H2", **extra):
    return {"employee": employee.pk, "period": period, **RATINGS, "goals": "Ship S5", **extra}


def make_review(org, employee_key="e1", reviewer_key="m1", status=ReviewStatus.DRAFT, period="2026-H2"):
    employee, reviewer = org[employee_key], org[reviewer_key].user
    review = services.create_review(actor=reviewer, employee=employee, data={"period": period, **RATINGS})
    if status in (ReviewStatus.SUBMITTED, ReviewStatus.ACKNOWLEDGED):
        review = services.submit(review, reviewer)
    if status == ReviewStatus.ACKNOWLEDGED:
        review = services.acknowledge(review, employee.user, "")
    return review


def error(res):
    return res.json()["error"]


# --- calculations --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "ratings, expected",
    [((4, 5, 3, 4), "4.00"), ((5, 4, 4, 4), "4.25"), ((1, 2, 2, 2), "1.75"), ((3, 3, 3, 4), "3.25"), ((5, 5, 5, 5), "5.00")],
)
def test_overall_is_the_average_to_two_decimals(ratings, expected):
    assert overall_rating(*ratings) == Decimal(expected)


def test_overall_is_none_while_a_rating_is_missing():
    assert overall_rating(4, None, 3, 2) is None
    assert overall_rating() is None


# --- create (BR-31, T-29) ----------------------------------------------------------------------


def test_manager_creates_a_draft_for_their_team_member(org):
    res = client_for(org["m1"]).post(REVIEWS, payload(org["e1"]), format="json")
    assert res.status_code == 201, res.content
    assert res.data["status"] == "draft"
    assert res.data["overall"] == "4.00"
    assert res.data["reviewer"] == org["m1"].user.pk
    assert AuditLog.objects.filter(action="review.created", entity_id=str(res.data["id"])).exists()


def test_hr_creates_a_review_for_anyone(org):
    res = client_for(org["hr"]).post(REVIEWS, payload(org["e2"]), format="json")
    assert res.status_code == 201, res.content


def test_T29_second_review_same_period_is_400_on_period(org):
    make_review(org)
    res = client_for(org["hr"]).post(REVIEWS, payload(org["e1"]), format="json")
    assert res.status_code == 400
    assert error(res)["code"] == "validation_error"
    assert "period" in error(res)["fields"]
    assert Review.objects.filter(employee=org["e1"]).count() == 1


def test_same_employee_other_period_is_fine(org):
    make_review(org)
    res = client_for(org["m1"]).post(REVIEWS, payload(org["e1"], period="2027-H1"), format="json")
    assert res.status_code == 201, res.content


@pytest.mark.parametrize("period", ["2026-H3", "2026H2", "26-H1", "2026-Q1", ""])
def test_period_format_is_validated(org, period):
    res = client_for(org["m1"]).post(REVIEWS, payload(org["e1"], period=period), format="json")
    assert res.status_code == 400
    assert "period" in error(res)["fields"]


def test_period_is_normalised_to_upper_case(org):
    res = client_for(org["m1"]).post(REVIEWS, payload(org["e1"], period="2026-h1"), format="json")
    assert res.status_code == 201
    assert res.data["period"] == "2026-H1"


@pytest.mark.parametrize("value", [0, 6, -1])
def test_rating_outside_1_to_5_is_400(org, value):
    res = client_for(org["m1"]).post(REVIEWS, payload(org["e1"], quality=value), format="json")
    assert res.status_code == 400
    assert "quality" in error(res)["fields"]


def test_rating_check_constraint_in_db(org):
    from django.db import IntegrityError, transaction

    review = make_review(org)
    with pytest.raises(IntegrityError), transaction.atomic():
        Review.objects.filter(pk=review.pk).update(teamwork=9)


def test_self_review_is_403_even_for_hr(org):
    res = client_for(org["hr"]).post(REVIEWS, payload(org["hr"]), format="json")
    assert res.status_code == 403
    assert error(res)["code"] == "forbidden"


def test_manager_cannot_review_someone_outside_their_team(org):
    res = client_for(org["m1"]).post(REVIEWS, payload(org["e2"]), format="json")
    assert res.status_code == 403


@pytest.mark.parametrize("role_key", ["e1", "payroll"])
def test_employee_and_payroll_cannot_create_reviews(org, role_key):
    target = org["e2"]
    res = client_for(org[role_key]).post(REVIEWS, payload(target), format="json")
    assert res.status_code == 403


def test_draft_may_have_missing_ratings_but_submit_requires_them(org):
    res = client_for(org["m1"]).post(
        REVIEWS, {"employee": org["e1"].pk, "period": "2026-H2", "quality": 4}, format="json"
    )
    assert res.status_code == 201, res.content
    assert res.data["overall"] is None
    res = client_for(org["m1"]).post(f"{REVIEWS}{res.data['id']}/submit/")
    assert res.status_code == 400
    assert set(error(res)["fields"]) == {"delivery", "teamwork", "communication"}


# --- edit / submit (submitted is read-only) ---------------------------------------------------------


def test_manager_edits_a_draft_and_overall_is_recomputed(org):
    review = make_review(org)
    res = client_for(org["m1"]).patch(f"{REVIEWS}{review.pk}/", {"teamwork": 5, "strengths": "Calm"}, format="json")
    assert res.status_code == 200, res.content
    assert res.data["overall"] == "4.50"
    assert res.data["strengths"] == "Calm"
    log = AuditLog.objects.get(action="review.updated", entity_id=str(review.pk))
    assert log.changes["teamwork"] == [3, 5]


def test_submitted_review_is_read_only(org):
    review = make_review(org, status=ReviewStatus.SUBMITTED)
    res = client_for(org["m1"]).patch(f"{REVIEWS}{review.pk}/", {"quality": 1}, format="json")
    assert res.status_code == 409
    assert error(res)["code"] == "invalid_transition"
    res = client_for(org["hr"]).patch(f"{REVIEWS}{review.pk}/", {"quality": 1}, format="json")
    assert res.status_code == 409
    review.refresh_from_db()
    assert review.quality == 4


def test_submit_twice_is_invalid_transition(org):
    review = make_review(org, status=ReviewStatus.SUBMITTED)
    res = client_for(org["m1"]).post(f"{REVIEWS}{review.pk}/submit/")
    assert res.status_code == 409
    assert error(res)["code"] == "invalid_transition"


def test_submit_sets_submitted_at_and_is_audited(org):
    review = make_review(org)
    res = client_for(org["m1"]).post(f"{REVIEWS}{review.pk}/submit/")
    assert res.status_code == 200, res.content
    assert res.data["status"] == "submitted"
    assert res.data["submitted_at"]
    assert AuditLog.objects.filter(action="review.submitted", entity_id=str(review.pk)).exists()


@pytest.mark.parametrize("field, value", [("status", "acknowledged"), ("overall", "5.00"), ("employee", 1)])
def test_read_only_fields_in_patch_are_400(org, field, value):
    review = make_review(org)
    res = client_for(org["m1"]).patch(f"{REVIEWS}{review.pk}/", {field: value}, format="json")
    assert res.status_code == 400
    assert field in error(res)["fields"]


def test_patch_period_to_a_taken_one_is_400(org):
    make_review(org, period="2026-H1")
    review = make_review(org, period="2026-H2")
    res = client_for(org["m1"]).patch(f"{REVIEWS}{review.pk}/", {"period": "2026-H1"}, format="json")
    assert res.status_code == 400
    assert "period" in error(res)["fields"]


def test_no_delete(org):
    review = make_review(org)
    assert client_for(org["hr"]).delete(f"{REVIEWS}{review.pk}/").status_code == 405


# --- acknowledge -----------------------------------------------------------------------------


def test_reviewed_employee_acknowledges_with_a_comment(org):
    review = make_review(org, status=ReviewStatus.SUBMITTED)
    res = client_for(org["e1"]).post(f"{REVIEWS}{review.pk}/acknowledge/", {"comment": "Fair."}, format="json")
    assert res.status_code == 200, res.content
    assert res.data["status"] == "acknowledged"
    assert res.data["employee_comment"] == "Fair."
    assert res.data["acknowledged_at"]


def test_acknowledge_without_comment(org):
    review = make_review(org, status=ReviewStatus.SUBMITTED)
    res = client_for(org["e1"]).post(f"{REVIEWS}{review.pk}/acknowledge/")
    assert res.status_code == 200
    assert res.data["employee_comment"] == ""


@pytest.mark.parametrize("who", ["m1", "hr"])
def test_only_the_reviewed_employee_can_acknowledge(org, who):
    review = make_review(org, status=ReviewStatus.SUBMITTED)
    res = client_for(org[who]).post(f"{REVIEWS}{review.pk}/acknowledge/")
    assert res.status_code == 403


def test_acknowledge_twice_is_invalid_transition(org):
    review = make_review(org, status=ReviewStatus.ACKNOWLEDGED)
    res = client_for(org["e1"]).post(f"{REVIEWS}{review.pk}/acknowledge/")
    assert res.status_code == 409
    assert error(res)["code"] == "invalid_transition"


def test_acknowledging_a_draft_is_404_because_the_employee_cannot_see_it(org):
    review = make_review(org)
    assert client_for(org["e1"]).post(f"{REVIEWS}{review.pk}/acknowledge/").status_code == 404


# --- scope (BR-33, D-49) ---------------------------------------------------------------------------


def _ids(res):
    assert res.status_code == 200, res.content
    return {row["id"] for row in res.data["results"]}


def test_drafts_are_hidden_from_the_reviewed_employee(org):
    draft = make_review(org)
    assert _ids(client_for(org["e1"]).get(REVIEWS)) == set()
    assert client_for(org["e1"]).get(f"{REVIEWS}{draft.pk}/").status_code == 404
    services.submit(draft, org["m1"].user)
    assert _ids(client_for(org["e1"]).get(REVIEWS)) == {draft.pk}


def test_hr_own_draft_review_is_hidden_from_hr(org):
    other_hr = hire(Role.HR_ADMIN)
    review = services.create_review(actor=other_hr.user, employee=org["hr"], data={"period": "2026-H2", **RATINGS})
    assert review.pk not in _ids(client_for(org["hr"]).get(REVIEWS))
    assert review.pk in _ids(client_for(other_hr).get(REVIEWS))


def test_scope_per_role(org):
    r_e1 = make_review(org, "e1", "m1", ReviewStatus.SUBMITTED)
    r_e2 = make_review(org, "e2", "m2", ReviewStatus.SUBMITTED)
    r_m1 = make_review(org, "m1", "hr", ReviewStatus.SUBMITTED)
    r_payroll = make_review(org, "payroll", "hr", ReviewStatus.SUBMITTED)
    assert _ids(client_for(org["hr"]).get(REVIEWS)) == {r_e1.pk, r_e2.pk, r_m1.pk, r_payroll.pk}
    assert _ids(client_for(org["m1"]).get(REVIEWS)) == {r_e1.pk, r_m1.pk}  # team + own
    assert _ids(client_for(org["e1"]).get(REVIEWS)) == {r_e1.pk}
    assert _ids(client_for(org["payroll"]).get(REVIEWS)) == {r_payroll.pk}
    for who, review in (("m1", r_e2), ("e1", r_e2), ("payroll", r_e1)):
        assert client_for(org[who]).get(f"{REVIEWS}{review.pk}/").status_code == 404


def test_manager_still_sees_reviews_they_wrote_after_the_employee_moved_team(org):
    review = make_review(org, "e1", "m1", ReviewStatus.SUBMITTED)
    org["e1"].manager = org["m2"]
    org["e1"].save(update_fields=["manager"])
    assert review.pk in _ids(client_for(org["m1"]).get(REVIEWS))


def test_list_filters_and_search(org):
    r1 = make_review(org, "e1", "m1", ReviewStatus.SUBMITTED)
    make_review(org, "e2", "m2", ReviewStatus.DRAFT)
    hr = client_for(org["hr"])
    assert _ids(hr.get(REVIEWS, {"status": "submitted"})) == {r1.pk}
    assert _ids(hr.get(REVIEWS, {"search": org["e1"].employee_no})) == {r1.pk}
    assert _ids(hr.get(REVIEWS, {"period": "2026-h2", "employee": org["e1"].pk})) == {r1.pk}


# --- tenancy (BR-37, T-39, T-40) ---------------------------------------------------------------------


def test_T39_other_company_reviews_are_404(org):
    review = make_review(org, status=ReviewStatus.SUBMITTED)
    other = CompanyFactory(slug="horizon", name="Horizon Logistics")
    foreign_hr = hire(Role.HR_ADMIN, company=other)
    client = client_for(foreign_hr)
    assert _ids(client.get(REVIEWS)) == set()
    assert client.get(f"{REVIEWS}{review.pk}/").status_code == 404
    assert client.patch(f"{REVIEWS}{review.pk}/", {"goals": "x"}, format="json").status_code == 404
    assert client.post(f"{REVIEWS}{review.pk}/submit/").status_code == 404


def test_T40_cross_tenant_employee_id_is_400(org):
    other = CompanyFactory(slug="horizon", name="Horizon Logistics")
    stranger = hire(company=other)
    res = client_for(org["hr"]).post(REVIEWS, payload(stranger), format="json")
    assert res.status_code == 400
    assert "employee" in error(res)["fields"]


def test_company_in_body_is_ignored(org):
    other = CompanyFactory(slug="horizon", name="Horizon Logistics")
    res = client_for(org["m1"]).post(REVIEWS, payload(org["e1"], company=other.pk), format="json")
    assert res.status_code == 201
    assert Review.objects.get(pk=res.data["id"]).company_id == org["e1"].company_id
