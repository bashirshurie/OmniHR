"""Row-level multi-tenancy (BR-37, D-14).

- TenantScopedAPIViewMixin: for plain APIViews (e.g. reports). Gives `self.company` and
  `self.scope(queryset)`; every company-data read in such a view must go through `scope()`.
- TenantScopedViewSetMixin: for GenericAPIView / ViewSets. Every queryset is filtered to the
  user's company first; role and ownership filters are layered on top by calling
  super().get_queryset(). Another company's record is simply not found → 404 (never 403,
  existence is not leaked). perform_create() sets `company` from the user.
- TenantPrimaryKeyRelatedField: an FK id sent by a client must belong to the user's company
  (works for any model with a `company` field, User included) → otherwise a 400 field error.
- TenantModelSerializer: uses that field for every auto-generated FK; `company` is read-only.

Guard (tests/test_tenancy.py): every API view must use one of the mixins above, or declare
`tenant_exempt = "<reason>"` on the class itself (not inherited).
"""

from django.db.models import UniqueConstraint
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied

TENANT_FIELD = "company"


def user_company_id(user):
    """The company of an authenticated user, or None (anonymous / superuser without company)."""
    if not (user and user.is_authenticated):
        return None
    return getattr(user, "company_id", None)


class TenantScopedAPIViewMixin:
    """For non-generic views: `class SummaryView(TenantScopedAPIViewMixin, APIView)`.

    `self.scope(Model.objects...)` → only the user's company (empty for a user without one).
    `self.company` → the user's Company, or 403 `forbidden` for a user without one.
    """

    tenant_field = TENANT_FIELD

    @property
    def company_id(self):
        return user_company_id(self.request.user)

    @property
    def company(self):
        if self.company_id is None:
            raise PermissionDenied("Your account is not linked to a company.", code="forbidden")
        return self.request.user.company

    def scope(self, queryset, field: str | None = None):
        """Filter by company. `field` is a lookup path to the company FK when the model reaches
        it through a relation (e.g. "employee__company"); default: the model's own `company`."""
        if self.company_id is None:
            return queryset.none()
        return queryset.filter(**{f"{field or self.tenant_field}_id": self.company_id})


class TenantScopedViewSetMixin(TenantScopedAPIViewMixin):
    """Put it first in the bases: `class XViewSet(TenantScopedViewSetMixin, viewsets.ModelViewSet)`.

    Subclasses that add role/ownership scoping must start from `super().get_queryset()`.
    """

    def get_queryset(self):
        return self.scope(super().get_queryset())

    def perform_create(self, serializer):
        serializer.save(**{f"{self.tenant_field}_id": self.company.pk})


class TenantPrimaryKeyRelatedField(serializers.PrimaryKeyRelatedField):
    """A PK from another company behaves exactly like a PK that does not exist:
    400 `{"field": ["Invalid pk \"7\" - object does not exist."]}`."""

    def get_queryset(self):
        queryset = super().get_queryset()
        request = self.context.get("request")
        company_id = user_company_id(getattr(request, "user", None))
        if company_id is None:
            return queryset.none()
        return queryset.filter(**{f"{TENANT_FIELD}_id": company_id})


class TenantModelSerializer(serializers.ModelSerializer):
    """ModelSerializer whose FK fields are tenant-scoped and whose `company` is never writable.

    Per-company UniqueConstraints (`fields=[company, ...]`) are checked here as a 400 field error:
    DRF cannot build its own validator for them because `company` is not client input."""

    serializer_related_field = TenantPrimaryKeyRelatedField

    def get_fields(self):
        fields = super().get_fields()
        if TENANT_FIELD in fields:
            fields[TENANT_FIELD] = serializers.PrimaryKeyRelatedField(read_only=True)
        return fields

    def validate(self, attrs):
        attrs = super().validate(attrs)
        self._validate_company_unique(attrs)
        return attrs

    def _validate_company_unique(self, attrs):
        model = self.Meta.model
        request = self.context.get("request")
        company_id = user_company_id(getattr(request, "user", None))
        if company_id is None:
            return
        for constraint in model._meta.constraints:
            names = list(getattr(constraint, "fields", ()) or ())
            if (
                not isinstance(constraint, UniqueConstraint)
                or TENANT_FIELD not in names
                or constraint.condition is not None
            ):
                continue
            others = [n for n in names if n != TENANT_FIELD]
            if not any(n in attrs for n in others):
                continue  # untouched by this request
            lookup = {f"{TENANT_FIELD}_id": company_id}
            for name in others:
                lookup[name] = attrs[name] if name in attrs else getattr(self.instance, name, None)
            queryset = model._default_manager.filter(**lookup)
            if self.instance is not None:
                queryset = queryset.exclude(pk=self.instance.pk)
            if queryset.exists():
                field = next(n for n in others if n in attrs)
                raise serializers.ValidationError(
                    {field: [f"A {model._meta.verbose_name} with this {field} already exists."]},
                    code="unique",
                )
