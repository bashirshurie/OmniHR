"""Shared settings. Environment-specific overrides live in dev.py / prod.py / test.py."""

import os
import re
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

import environ
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
DOTENV_PATH = BASE_DIR / ".env"
_DOTENV_KEYS = "OMNIHR_DOTENV_KEYS"


def _load_dotenv(path):
    """`.env` fills only what the OS environment does not set (real env vars win, e.g. systemd).
    Keys that an earlier load copied from `.env` into os.environ — inherited by `runserver`'s
    reloaded child from the autoreloader parent — are dropped first and read again, so an edited
    `.env` takes effect on the next reload instead of the parent's stale copy (the Mon–Fri bug)."""
    for key in filter(None, os.environ.get(_DOTENV_KEYS, "").split(",")):
        os.environ.pop(key, None)
    before = set(os.environ)
    environ.Env.read_env(path)
    os.environ[_DOTENV_KEYS] = ",".join(sorted(set(os.environ) - before - {_DOTENV_KEYS}))


_load_dotenv(DOTENV_PATH)

SECRET_KEY = env("SECRET_KEY")
DEBUG = env.bool("DEBUG", default=False)
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=[])
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # third party
    "rest_framework",
    "rest_framework_simplejwt",
    "rest_framework_simplejwt.token_blacklist",
    "django_filters",
    "drf_spectacular",
    "corsheaders",
    # local
    "apps.core",
    "apps.organization",
    "apps.accounts",
    "apps.audit",
    "apps.recruitment",
    "apps.employees",
    "apps.leave",
    "apps.attendance",
    "apps.payroll",
    "apps.performance",
    "apps.offboarding",
    "apps.reports",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("POSTGRES_DB", default="omnihr"),
        "USER": env("POSTGRES_USER", default="omnihr"),
        "PASSWORD": env("POSTGRES_PASSWORD"),
        "HOST": env("POSTGRES_HOST", default="localhost"),
        "PORT": env("POSTGRES_PORT", default="5432"),
        "CONN_MAX_AGE": 60,
        "CONN_HEALTH_CHECKS": True,
    }
}

# Shared across Gunicorn workers (throttling needs a shared store). Run `createcachetable`.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "omnihr_cache",
    }
}

AUTH_USER_MODEL = "accounts.User"

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
    "django.contrib.auth.hashers.ScryptPasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Africa/Nairobi"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
# Private: never served directly (no MEDIA_URL route). CVs are downloaded through an
# authorised view (BR-06); in production Nginx serves them via X-Accel-Redirect from an
# `internal` location mapped to X_ACCEL_PREFIX.
MEDIA_ROOT = env.path("MEDIA_ROOT", default=BASE_DIR / "media")
USE_X_ACCEL = env.bool("USE_X_ACCEL", default=False)
X_ACCEL_PREFIX = "/protected-media/"

# BR-06: CV uploads
CV_MAX_BYTES = 5 * 1024 * 1024

# Django admin (D-56). Never under /admin/: that prefix belongs to SPA routes (/admin/employees, ...).
# One path segment with a trailing slash; production sets a non-guessable value (ops-<random>/).
# Nginx proxies only this prefix to Gunicorn (deploy/admin-nginx.sh renders the location from it).
# Reserved: prefixes Nginx or the SPA already route elsewhere.
ADMIN_URL_RESERVED = {"admin", "api", "static", "assets", "health", "media", "protected-media"}


def validate_admin_url(value):
    """Return `value` if it is a usable DJANGO_ADMIN_URL, else raise ImproperlyConfigured."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*/", value):
        raise ImproperlyConfigured(
            f"DJANGO_ADMIN_URL must be one path segment with a trailing slash, e.g. 'ops-1a2b3c/', got {value!r}."
        )
    if value[:-1].lower() in ADMIN_URL_RESERVED:
        raise ImproperlyConfigured(f"DJANGO_ADMIN_URL {value!r} collides with a path Nginx or the SPA already uses.")
    return value


DJANGO_ADMIN_URL = validate_admin_url(env("DJANGO_ADMIN_URL", default="django-admin/"))

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Business calendar (A-03, D-08 Approved): Saturday–Thursday, Friday is the weekend.
WORK_WEEK = env.list("WORK_WEEK", default=["SAT", "SUN", "MON", "TUE", "WED", "THU"])
WORK_DAY_HOURS = 8  # every working day (no half-days, Known limitations)

# Payroll (A-04: simulated). Flat tax on gross, SPEC §6; a fraction, e.g. 0.05 = 5 %.
try:
    PAYROLL_TAX_RATE = Decimal(env("PAYROLL_TAX_RATE", default="0.05"))
except InvalidOperation as exc:
    raise ImproperlyConfigured("PAYROLL_TAX_RATE must be a number such as 0.05.") from exc
if not (0 <= PAYROLL_TAX_RATE < 1):
    raise ImproperlyConfigured(f"PAYROLL_TAX_RATE must be in [0, 1), got {PAYROLL_TAX_RATE}.")

# --- DRF -------------------------------------------------------------------
# BR-34: login attempts per client IP. Production keeps the default; local dev may raise it in .env.
LOGIN_THROTTLE_RATE = env("LOGIN_THROTTLE_RATE", default="5/min")
if not re.fullmatch(r"\d+/(s|sec|m|min|h|hour|d|day)", LOGIN_THROTTLE_RATE):
    raise ImproperlyConfigured(f"LOGIN_THROTTLE_RATE must look like '5/min', got {LOGIN_THROTTLE_RATE!r}.")

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
        "apps.core.permissions.PasswordChangeNotRequired",
    ],
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_PAGINATION_CLASS": "apps.core.pagination.StandardPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "apps.core.exceptions.exception_handler",
    "DEFAULT_THROTTLE_RATES": {
        "login": LOGIN_THROTTLE_RATE,
        "public_apply": "10/hour",
    },
    # Nginx sits in front of Gunicorn: take the client IP from X-Forwarded-For.
    "NUM_PROXIES": env.int("NUM_PROXIES", default=1),
}

# --- JWT (D-04) ---------------------------------------------------------------
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=1),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
}

# Refresh-token cookie (httpOnly, path-scoped to the auth endpoints)
REFRESH_COOKIE_NAME = "refresh"
REFRESH_COOKIE_PATH = "/api/v1/auth/"
REFRESH_COOKIE_SECURE = False  # True in prod
REFRESH_COOKIE_SAMESITE = "Strict"

# The SPA reads the CSRF cookie and echoes it in X-CSRFToken (double-submit).
CSRF_COOKIE_HTTPONLY = False
CSRF_COOKIE_SAMESITE = "Strict"
SESSION_COOKIE_HTTPONLY = True

# --- OpenAPI -----------------------------------------------------------------
SPECTACULAR_SETTINGS = {
    "TITLE": "OmniHR API",
    "DESCRIPTION": "OmniHR REST API (v1). Errors: {\"error\": {\"code\", \"message\", \"fields\"}}.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SCHEMA_PATH_PREFIX": r"/api/v1",
    "COMPONENT_SPLIT_REQUEST": True,
    "ENUM_NAME_OVERRIDES": {
        "JobStatusEnum": "apps.recruitment.models.JobStatus",
        "ApplicationStatusEnum": "apps.recruitment.models.ApplicationStatus",
        "InterviewStatusEnum": "apps.recruitment.models.InterviewStatus",
        "OfferStatusEnum": "apps.recruitment.models.OfferStatus",
        "EmployeeStatusEnum": "apps.employees.models.EmployeeStatus",
        "OwnerRoleEnum": "apps.employees.models.OwnerRole",
    },
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}
