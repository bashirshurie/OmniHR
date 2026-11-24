import logging
import os
import sys

from django.apps import AppConfig

logger = logging.getLogger("omnihr.calendar")


def _watch_dotenv(sender, **kwargs):
    """runserver: editing backend/.env restarts the server like a .py change does."""
    from django.conf import settings

    sender.extra_files.add(settings.DOTENV_PATH)


class LeaveConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.leave"
    label = "leave"

    def ready(self):
        from django.conf import settings
        from django.utils.autoreload import autoreload_started

        from .calculations import WEEKDAY_CODES, work_weekdays

        autoreload_started.connect(_watch_dotenv)
        weekdays = work_weekdays()  # invalid WORK_WEEK codes fail here, at startup
        # Once per serving process: runserver's autoreloader parent (no RUN_MAIN) serves nothing.
        if "runserver" in sys.argv and os.environ.get("RUN_MAIN") != "true":
            return
        weekend = [code for i, code in enumerate(WEEKDAY_CODES) if i not in weekdays]
        logger.info(
            "Effective WORK_WEEK=%s (weekend: %s, %s h/day)",
            ",".join(settings.WORK_WEEK),
            ",".join(weekend) or "none",
            settings.WORK_DAY_HOURS,
        )
