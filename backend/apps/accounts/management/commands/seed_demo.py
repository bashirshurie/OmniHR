"""Idempotent demo data: one user per role (fictional people). Safe to run repeatedly."""

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.models import Role, User

DEMO_PASSWORD = "Demo@12345"

DEMO_USERS = [
    ("hr@omnihr.demo", "Amina Warsame", Role.HR_ADMIN),
    ("manager@omnihr.demo", "Daniel Otieno", Role.HIRING_MANAGER),
    ("employee@omnihr.demo", "Faith Njeri", Role.EMPLOYEE),
    ("payroll@omnihr.demo", "Hassan Abdi", Role.PAYROLL_OFFICER),
]


class Command(BaseCommand):
    help = "Create or reset the demo users (one per role). Password: Demo@12345."

    @transaction.atomic
    def handle(self, *args, **options):
        rows = []
        for email, full_name, role in DEMO_USERS:
            user, created = User.objects.update_or_create(
                email=email,
                defaults={
                    "full_name": full_name,
                    "role": role,
                    "is_active": True,
                    "must_change_password": False,
                },
            )
            user.set_password(DEMO_PASSWORD)
            user.save(update_fields=["password", "updated_at"])
            rows.append((role.label, email, "created" if created else "updated"))

        self.stdout.write(self.style.SUCCESS("Demo users ready (fictional data):"))
        header = f"{'Role':<16} {'Email':<24} {'Password':<12} Status"
        self.stdout.write(header)
        self.stdout.write("-" * len(header))
        for role_label, email, state in rows:
            self.stdout.write(f"{role_label:<16} {email:<24} {DEMO_PASSWORD:<12} {state}")
