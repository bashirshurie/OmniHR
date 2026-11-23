from .base import *  # noqa: F401,F403
from .base import INSTALLED_APPS

DEBUG = False
ALLOWED_HOSTS = ["testserver", "localhost"]

# Test-only app with a dummy stateful model for transition() tests.
INSTALLED_APPS = [*INSTALLED_APPS, "tests.testapp"]

# Per-process cache is enough for tests; cleared between tests in conftest.
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

# Fast hashing in tests only.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
