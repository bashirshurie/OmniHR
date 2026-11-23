"""Row-level multi-tenancy (BR-37, D-14): T-39 tenant isolation, T-40 cross-tenant FK rejected,
plus the guard rail that every API view is tenant-scoped or explicitly exempt."""

import pytest
from django.db import IntegrityError
from django.urls import get_resolver, path
from rest_framework import viewsets
from rest_framework.generics import GenericAPIView
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.test import APIClient
from rest_framework.views import APIView

from apps.accounts.models import Role, User
from apps.audit.models import AuditLog
from apps.audit.services import log_action
from apps.core.tenancy import TenantScopedAPIViewMixin, TenantScopedViewSetMixin
from tests.testapp.models import Folder, Note

from .conftest import login
from .factories import CompanyFactory, UserFactory
from .test_me_and_gate import _iter_views

pytestmark = pytest.mark.django_db

ME_URL = "/api/v1/me/"
AUDIT_URL = "/api/v1/audit-logs/"
FOLDERS_URL = "/api/v1/test/folders/"
NOTES_URL = "/api/v1/test/notes/"


@pytest.fixture
def omni(db):
    return CompanyFactory(slug="omniteckno", name="OmniTeckno")


@pytest.fixture
def horizon(db):
    return CompanyFactory(slug="horizon", name="Horizon Logistics")


def _assert_not_found(res):
    assert res.status_code == 404, res.content
    assert res.data["error"]["code"] == "not_found"


# --- guard rail ------------------------------------------------------------------------------------


PROJECT_MODULES = ("apps.", "tests.")


def tenant_guard_problem(cls) -> str | None:
    """Why `cls` violates the tenancy guard, or None if it is fine.

    Every API view must be tenant-scoped or say why not:
    - `tenant_exempt = "<reason>"` declared on the class itself (an inherited exemption does
      not count, so a new subclass must decide for itself);
    - otherwise a GenericAPIView / ViewSet must use TenantScopedViewSetMixin (scoped
      get_queryset + perform_create), and a plain APIView TenantScopedAPIViewMixin.
    Third-party views are only accepted when public (AllowAny), e.g. the OpenAPI schema/docs.
    """
    exempt = cls.__dict__.get("tenant_exempt")
    if exempt is not None:
        return None if isinstance(exempt, str) and exempt.strip() else "empty tenant_exempt reason"
    if not cls.__module__.startswith(PROJECT_MODULES) and AllowAny in cls.permission_classes:
        return None
    if issubclass(cls, GenericAPIView):
        if issubclass(cls, TenantScopedViewSetMixin):
            return None
        return "generic view without TenantScopedViewSetMixin"
    if issubclass(cls, TenantScopedAPIViewMixin):
        return None
    return "APIView without TenantScopedAPIViewMixin or tenant_exempt"


def find_unscoped_views(patterns):
    missing = []
    for route, cls in _iter_views(patterns):
        if not issubclass(cls, APIView):
            continue
        problem = tenant_guard_problem(cls)
        if problem:
            missing.append((route, problem))
    return missing


def test_every_api_view_is_tenant_scoped_or_explicitly_exempt():
    assert find_unscoped_views(get_resolver().url_patterns) == []
    assert find_unscoped_views(get_resolver("tests.testapp.urls").url_patterns) == []


def test_guard_catches_unscoped_views():
    class LeakyViewSet(viewsets.ReadOnlyModelViewSet):
        queryset = Folder.objects.all()

    class PublicLeakyViewSet(viewsets.ReadOnlyModelViewSet):  # AllowAny is no excuse in our code
        queryset = Folder.objects.all()
        permission_classes = [AllowAny]

    class LeakySummaryView(APIView):  # e.g. a future reports/summary that forgets scoping
        def get(self, request):
            return Response({"folders": Folder.objects.count()})

    class WrongMixinViewSet(TenantScopedAPIViewMixin, viewsets.ReadOnlyModelViewSet):
        queryset = Folder.objects.all()  # get_queryset is NOT scoped by the APIView mixin

    class BlankReasonView(APIView):
        tenant_exempt = "  "

    class ExemptView(APIView):
        tenant_exempt = "Reads no company data."

    class InheritsExemptionView(ExemptView):  # must declare its own reason
        pass

    class ScopedSummaryView(TenantScopedAPIViewMixin, APIView):
        pass

    class ScopedViewSet(TenantScopedViewSetMixin, viewsets.ReadOnlyModelViewSet):
        queryset = Folder.objects.all()

    def route(name, view):
        return path(f"{name}/", view)

    patterns = [
        route("leaky-viewset", LeakyViewSet.as_view({"get": "list"})),
        route("public-leaky-viewset", PublicLeakyViewSet.as_view({"get": "list"})),
        route("leaky-summary", LeakySummaryView.as_view()),
        route("wrong-mixin", WrongMixinViewSet.as_view({"get": "list"})),
        route("blank-reason", BlankReasonView.as_view()),
        route("inherits-exemption", InheritsExemptionView.as_view()),
        route("exempt", ExemptView.as_view()),
        route("scoped-summary", ScopedSummaryView.as_view()),
        route("scoped-viewset", ScopedViewSet.as_view({"get": "list"})),
    ]
    assert [r for r, _ in find_unscoped_views(patterns)] == [
        "leaky-viewset/",
        "public-leaky-viewset/",
        "leaky-summary/",
        "wrong-mixin/",
        "blank-reason/",
        "inherits-exemption/",
    ]


@pytest.mark.urls("tests.testapp.urls")
def test_plain_apiview_mixin_scopes_to_own_company(auth_client, omni, horizon):
    Folder.objects.create(company=omni, name="a")
    Folder.objects.create(company=omni, name="b")
    Folder.objects.create(company=horizon, name="c")
    client, _ = auth_client(Role.HR_ADMIN, company=horizon)
    assert client.get("/api/v1/test/folder-stats/").data == {"company": "horizon", "folders": 1}

    su_client, _ = auth_client(Role.HR_ADMIN, company=None, is_superuser=True)
    res = su_client.get("/api/v1/test/folder-stats/")
    assert res.status_code == 403
    assert res.data["error"]["code"] == "forbidden"


# --- users and me/ ---------------------------------------------------------------------------------


def test_me_returns_company(api_client, horizon):
    user = UserFactory(company=horizon, role=Role.HR_ADMIN)
    res = login(api_client, user)
    assert res.data["user"]["company"] == {"id": horizon.id, "name": "Horizon Logistics", "slug": "horizon"}
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['access']}")
    assert api_client.get(ME_URL).data["company"] == {
        "id": horizon.id,
        "name": "Horizon Logistics",
        "slug": "horizon",
    }


def test_non_superuser_must_have_a_company(db):
    with pytest.raises(IntegrityError):
        User.objects.create_user("nocompany@omnihr.test", "x", full_name="No Company")


def test_superuser_without_company_sees_no_tenant_data(auth_client, omni):
    log_action(actor=None, action="x", entity="Widget", company_id=omni.id)
    Folder.objects.create(company=omni, name="Omni")
    client, user = auth_client(Role.HR_ADMIN, company=None, is_superuser=True)
    assert user.company is None
    assert client.get(ME_URL).data["company"] is None
    assert client.get(AUDIT_URL).data["count"] == 0


@pytest.mark.urls("tests.testapp.urls")
def test_superuser_without_company_cannot_create_tenant_records(auth_client):
    client, _ = auth_client(Role.HR_ADMIN, company=None, is_superuser=True)
    assert client.get(FOLDERS_URL).data["count"] == 0
    res = client.post(FOLDERS_URL, {"name": "x"}, format="json")
    assert res.status_code == 403
    assert res.data["error"]["code"] == "forbidden"
    assert not Folder.objects.exists()


# --- audit log isolation (BR-37 + BR-36) -----------------------------------------------------------


def test_horizon_hr_sees_only_own_company_audit_logs(auth_client, omni, horizon):
    omni_client, omni_hr = auth_client(Role.HR_ADMIN, company=omni)
    omni_entry = log_action(actor=omni_hr, action="job.approve", entity="Job", entity_id=1)
    horizon_client, horizon_hr = auth_client(Role.HR_ADMIN, company=horizon)
    log_action(actor=horizon_hr, action="job.approve", entity="Job", entity_id=2)

    rows = horizon_client.get(AUDIT_URL, {"page_size": 100}).data["results"]
    assert rows and {r["actor"] for r in rows} == {horizon_hr.id}
    assert omni_entry.id not in {r["id"] for r in rows}
    _assert_not_found(horizon_client.get(f"{AUDIT_URL}{omni_entry.id}/"))

    # search/filter cannot reach across tenants either
    assert horizon_client.get(AUDIT_URL, {"actor": omni_hr.id}).data["count"] == 0
    assert horizon_client.get(AUDIT_URL, {"search": omni_hr.email}).data["count"] == 0

    # and the other way round
    omni_ids = {r["id"] for r in omni_client.get(AUDIT_URL, {"page_size": 100}).data["results"]}
    assert omni_entry.id in omni_ids
    assert all(AuditLog.objects.get(pk=i).company_id == omni.id for i in omni_ids)


def test_failed_login_is_audited_under_the_targeted_users_company(api_client, omni, horizon):
    victim = UserFactory(company=omni)
    assert login(api_client, victim, password="wrong").status_code == 401
    api_client.post("/api/v1/auth/login/", {"email": "ghost@nowhere.test", "password": "x"}, format="json")

    known = AuditLog.objects.get(action="auth.login_failed", entity_id=str(victim.id))
    assert known.company_id == omni.id
    unknown = AuditLog.objects.get(action="auth.login_failed", entity_id="")
    assert unknown.company_id is None  # not attributable → no tenant sees it via the API


def test_log_action_defaults_to_actor_company(omni):
    actor = UserFactory(company=omni)
    assert log_action(actor=actor, action="x", entity="Widget").company_id == omni.id
    assert log_action(actor=None, action="x", entity="Widget").company_id is None


# --- T-39: tenant isolation across endpoints (test app) --------------------------------------------


@pytest.mark.urls("tests.testapp.urls")
def test_other_company_records_are_404_on_every_method(auth_client, omni, horizon):
    omni_folder = Folder.objects.create(company=omni, name="Omni secret")
    client, _ = auth_client(Role.HR_ADMIN, company=horizon)
    Folder.objects.create(company=horizon, name="Mine")

    listed = client.get(FOLDERS_URL).data
    assert [r["name"] for r in listed["results"]] == ["Mine"]

    detail = f"{FOLDERS_URL}{omni_folder.id}/"
    _assert_not_found(client.get(detail))
    _assert_not_found(client.patch(detail, {"name": "hacked"}, format="json"))
    _assert_not_found(client.put(detail, {"name": "hacked"}, format="json"))
    _assert_not_found(client.delete(detail))
    omni_folder.refresh_from_db()
    assert omni_folder.name == "Omni secret"


@pytest.mark.urls("tests.testapp.urls")
def test_perform_create_ignores_company_in_body(auth_client, omni, horizon):
    client, _ = auth_client(Role.HR_ADMIN, company=horizon)
    res = client.post(FOLDERS_URL, {"name": "Inbox", "company": omni.id}, format="json")
    assert res.status_code == 201, res.content
    assert res.data["company"] == horizon.id
    assert Folder.objects.get(pk=res.data["id"]).company_id == horizon.id


@pytest.mark.urls("tests.testapp.urls")
def test_update_cannot_move_a_record_to_another_company(auth_client, omni, horizon):
    client, _ = auth_client(Role.HR_ADMIN, company=horizon)
    folder = Folder.objects.create(company=horizon, name="Inbox")
    res = client.patch(f"{FOLDERS_URL}{folder.id}/", {"company": omni.id, "name": "Renamed"}, format="json")
    assert res.status_code == 200
    folder.refresh_from_db()
    assert (folder.company_id, folder.name) == (horizon.id, "Renamed")


def test_per_company_unique_constraint_allows_same_value_in_two_companies(omni, horizon):
    Folder.objects.create(company=omni, name="Inbox")
    Folder.objects.create(company=horizon, name="Inbox")
    with pytest.raises(IntegrityError):
        Folder.objects.create(company=omni, name="Inbox")


# --- T-40: cross-tenant FK ids rejected ------------------------------------------------------------


@pytest.mark.urls("tests.testapp.urls")
def test_cross_tenant_fk_id_is_rejected_with_field_error(auth_client, omni, horizon):
    omni_folder = Folder.objects.create(company=omni, name="Omni")
    client, _ = auth_client(Role.HR_ADMIN, company=horizon)

    res = client.post(NOTES_URL, {"title": "x", "folder": omni_folder.id}, format="json")
    assert res.status_code == 400
    assert res.data["error"]["code"] == "validation_error"
    assert set(res.data["error"]["fields"]) == {"folder"}
    # same message as a non-existent id: existence is not leaked
    missing = client.post(NOTES_URL, {"title": "x", "folder": 999999}, format="json")
    cross_msg = res.data["error"]["fields"]["folder"][0].replace(str(omni_folder.id), "<id>")
    missing_msg = missing.data["error"]["fields"]["folder"][0].replace("999999", "<id>")
    assert cross_msg == missing_msg
    assert not Note.objects.exists()


@pytest.mark.urls("tests.testapp.urls")
def test_cross_tenant_user_fk_id_is_rejected(auth_client, omni, horizon):
    omni_user = UserFactory(company=omni, role=Role.HIRING_MANAGER)
    client, _ = auth_client(Role.HR_ADMIN, company=horizon)
    colleague = UserFactory(company=horizon, role=Role.HIRING_MANAGER)
    folder = Folder.objects.create(company=horizon, name="Mine")

    res = client.post(
        NOTES_URL, {"title": "x", "folder": folder.id, "assignee": omni_user.id}, format="json"
    )
    assert res.status_code == 400
    assert set(res.data["error"]["fields"]) == {"assignee"}
    assert not Note.objects.exists()

    ok = client.post(
        NOTES_URL, {"title": "x", "folder": folder.id, "assignee": colleague.id}, format="json"
    )
    assert ok.status_code == 201, ok.content
    assert (ok.data["assignee"], ok.data["company"]) == (colleague.id, horizon.id)

    # and an update cannot re-point the FK across tenants
    note_url = f"{NOTES_URL}{ok.data['id']}/"
    res = client.patch(note_url, {"assignee": omni_user.id}, format="json")
    assert res.status_code == 400
    assert "assignee" in res.data["error"]["fields"]


def test_anonymous_client_gets_401_not_data(db):
    assert APIClient().get(AUDIT_URL).status_code == 401


@pytest.mark.urls("tests.testapp.urls")
def test_per_company_unique_is_a_400_field_error_not_a_500(auth_client, omni, horizon):
    Folder.objects.create(company=omni, name="Inbox")  # same name, other tenant: no conflict
    client, _ = auth_client(Role.HR_ADMIN, company=horizon)
    assert client.post(FOLDERS_URL, {"name": "Inbox"}, format="json").status_code == 201

    res = client.post(FOLDERS_URL, {"name": "Inbox"}, format="json")
    assert res.status_code == 400
    assert set(res.data["error"]["fields"]) == {"name"}

    other = client.post(FOLDERS_URL, {"name": "Other"}, format="json").data["id"]
    res = client.patch(f"{FOLDERS_URL}{other}/", {"name": "Inbox"}, format="json")
    assert res.status_code == 400
    assert client.patch(f"{FOLDERS_URL}{other}/", {"name": "Other"}, format="json").status_code == 200
