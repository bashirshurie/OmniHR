from .base import *  # noqa: F401,F403
from .base import INSTALLED_APPS, REST_FRAMEWORK

DEBUG = False
ALLOWED_HOSTS = ["testserver", "localhost"]

# Test-only app with a dummy stateful model for transition() tests.
INSTALLED_APPS = [*INSTALLED_APPS, "tests.testapp"]

# Per-process cache is enough for tests; cleared between tests in conftest.
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

# Fast hashing in tests only.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

# T-32 tests the production rule (BR-34) whatever LOGIN_THROTTLE_RATE the local .env sets.
LOGIN_THROTTLE_RATE = "5/min"
REST_FRAMEWORK = {
    **REST_FRAMEWORK,
    "DEFAULT_THROTTLE_RATES": {**REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"], "login": LOGIN_THROTTLE_RATE},
}
