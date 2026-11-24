"""Mark open attendance records of previous days as incomplete (BR-24). Safe to run repeatedly,
e.g. nightly from cron (Africa/Nairobi):

    5 0 * * *  cd /srv/omnihr/backend && .venv/bin/python manage.py close_open_attendance
"""

from django.core.management.base import BaseCommand

from apps.attendance.services import close_open_attendance


class Command(BaseCommand):
    help = "Open attendance records from previous days → incomplete."

    def handle(self, *args, **options):
        count = close_open_attendance()
        self.stdout.write(self.style.SUCCESS(f"Attendance records marked incomplete: {count}"))
