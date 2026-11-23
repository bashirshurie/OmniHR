import factory

from apps.accounts.models import Role, User
from apps.organization.models import Company

DEFAULT_PASSWORD = "Str0ng!Passw0rd"
DEFAULT_COMPANY_SLUG = "acme-test"


class CompanyFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Company
        django_get_or_create = ("slug",)

    name = factory.Sequence(lambda n: f"Test Company {n}")
    slug = factory.Sequence(lambda n: f"test-company-{n}")
    is_active = True


class UserFactory(factory.django.DjangoModelFactory):
    """Users share one default test company unless `company=` is given, so single-tenant
    tests keep working; tenancy tests pass a second company explicitly."""

    class Meta:
        model = User
        skip_postgeneration_save = True

    company = factory.SubFactory(CompanyFactory, slug=DEFAULT_COMPANY_SLUG, name="Acme Test Co")
    email = factory.Sequence(lambda n: f"user{n}@omnihr.test")
    full_name = factory.Faker("name")
    role = Role.EMPLOYEE
    is_active = True
    must_change_password = False

    @factory.post_generation
    def password(self, create, extracted, **kwargs):
        self.set_password(extracted or DEFAULT_PASSWORD)
        if create:
            self.save(update_fields=["password"])
