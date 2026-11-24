from datetime import timedelta
from decimal import Decimal

import factory
from django.utils import timezone

from apps.accounts.models import Role, User
from apps.organization.models import Company, Department
from apps.recruitment.models import (
    Application,
    ApplicationStatus,
    Candidate,
    Interview,
    InterviewStatus,
    Job,
    JobStatus,
    Offer,
    OfferStatus,
)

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


def default_company():
    return CompanyFactory(slug=DEFAULT_COMPANY_SLUG, name="Acme Test Co")


class DepartmentFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Department

    company = factory.LazyFunction(default_company)
    name = factory.Sequence(lambda n: f"Department {n}")


class JobFactory(factory.django.DjangoModelFactory):
    """An open job closing in 30 days; its department and hiring manager share its company."""

    class Meta:
        model = Job

    company = factory.LazyFunction(default_company)
    title = factory.Sequence(lambda n: f"Job {n}")
    description = "Fictional job."
    department = factory.LazyAttribute(lambda o: DepartmentFactory(company=o.company))
    hiring_manager = factory.LazyAttribute(
        lambda o: UserFactory(company=o.company, role=Role.HIRING_MANAGER)
    )
    headcount = 1
    salary_min = Decimal("1000.00")
    salary_max = Decimal("2000.00")
    status = JobStatus.OPEN
    closes_on = factory.LazyFunction(lambda: timezone.localdate() + timedelta(days=30))


class CandidateFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Candidate

    company = factory.LazyFunction(default_company)
    full_name = factory.Faker("name")
    email = factory.Sequence(lambda n: f"candidate{n}@example.com")


class ApplicationFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Application

    job = factory.SubFactory(JobFactory)
    company = factory.SelfAttribute("job.company")
    candidate = factory.LazyAttribute(lambda o: CandidateFactory(company=o.company))
    status = ApplicationStatus.APPLIED


class InterviewFactory(factory.django.DjangoModelFactory):
    """A scheduled interview tomorrow; the interviewer is the job hiring manager by default."""

    class Meta:
        model = Interview

    application = factory.SubFactory(ApplicationFactory, status=ApplicationStatus.INTERVIEW)
    company = factory.SelfAttribute("application.company")
    interviewer = factory.SelfAttribute("application.job.hiring_manager")
    scheduled_at = factory.LazyFunction(lambda: timezone.now() + timedelta(days=1))
    duration_min = 60
    status = InterviewStatus.SCHEDULED


class OfferFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Offer

    application = factory.SubFactory(ApplicationFactory, status=ApplicationStatus.INTERVIEW)
    company = factory.SelfAttribute("application.company")
    salary = Decimal("1500.00")
    start_date = factory.LazyFunction(lambda: timezone.localdate() + timedelta(days=30))
    status = OfferStatus.DRAFT
