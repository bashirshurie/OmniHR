"""Production (single droplet: Nginx → Gunicorn unix socket → Django, D-55). Everything comes from the
environment (systemd `EnvironmentFile=/srv/omnihr/.env`); SECRET_KEY / POSTGRES_PASSWORD missing → startup fails."""

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F401,F403
from .base import DJANGO_ADMIN_URL, env

DEBUG = False

# D-56: the admin path must be set explicitly and must not be the guessable dev default.
if not env.str("DJANGO_ADMIN_URL", default="") or DJANGO_ADMIN_URL == "django-admin/":
    raise ImproperlyConfigured("Set a non-guessable DJANGO_ADMIN_URL in /srv/omnihr/.env, e.g. ops-<random hex>/.")
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS")
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS")

# Same-origin in production: no CORS headers at all.
CORS_ALLOWED_ORIGINS: list[str] = []

# HTTPS (Nginx terminates TLS and sets X-Forwarded-Proto)
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SECURE_REDIRECT_EXEMPT = [r"^health/$"]  # liveness probe also answers over plain HTTP
SECURE_HSTS_SECONDS = 60 * 60 * 24 * 365
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
REFRESH_COOKIE_SECURE = True  # SameSite stays "Strict" (SPEC §7), path /api/v1/auth/

# Files: collectstatic target served by Nginx; private uploads only via X-Accel-Redirect (BR-06).
STATIC_ROOT = env.path("STATIC_ROOT", default="/srv/omnihr/static")
MEDIA_ROOT = env.path("MEDIA_ROOT", default="/srv/omnihr/media")
USE_X_ACCEL = env.bool("USE_X_ACCEL", default=True)

# Email stays simulated (A-01): printed to the log.
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

# stdout → journald (which adds the timestamp). Request errors propagate to root with traceback.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(levelname)s %(name)s %(message)s"}},
    "handlers": {
        "console": {"class": "logging.StreamHandler", "stream": "ext://sys.stdout", "formatter": "plain"},
    },
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "django": {"handlers": [], "level": "INFO", "propagate": True},
    },
}
