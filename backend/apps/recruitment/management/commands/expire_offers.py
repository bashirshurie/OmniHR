"""Expire sent offers past expires_at (D-21). Safe to run repeatedly, e.g. hourly from cron:

    0 * * * *  cd /srv/omnihr/backend && .venv/bin/python manage.py expire_offers
"""

from django.core.management.base import BaseCommand

from apps.recruitment.services import expire_due_offers


class Command(BaseCommand):
    help = "Mark sent offers past their expiry as expired and reject their applications."

    def handle(self, *args, **options):
        count = expire_due_offers()
        self.stdout.write(self.style.SUCCESS(f"Expired offers: {count}"))
