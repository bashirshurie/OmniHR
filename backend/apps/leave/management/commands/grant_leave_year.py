"""Grant next year's leave balances (D-33). Idempotent: existing balances are left untouched.

    manage.py grant_leave_year 2027            # every company
    manage.py grant_leave_year 2027 --company omniteckno
"""

from django.core.management.base import BaseCommand, CommandError

from apps.leave.services import grant_leave_year
from apps.organization.models import Company


class Command(BaseCommand):
    help = "Create the year's LeaveBalance (+ grant ledger entry) for every onboarding/active employee."

    def add_arguments(self, parser):
        parser.add_argument("year", type=int)
        parser.add_argument("--company", help="Company slug (default: all companies)")

    def handle(self, *args, year, company=None, **options):
        if not 2000 <= year <= 2100:
            raise CommandError("year must be between 2000 and 2100")
        target = None
        if company:
            target = Company.objects.filter(slug=company).first()
            if target is None:
                raise CommandError(f"Unknown company slug: {company}")
        created = grant_leave_year(year, company=target)
        self.stdout.write(self.style.SUCCESS(f"Leave balances created for {year}: {created}"))
