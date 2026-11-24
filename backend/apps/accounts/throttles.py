from rest_framework.throttling import SimpleRateThrottle


class LoginRateThrottle(SimpleRateThrottle):
    """BR-34: login attempts per client IP (X-Forwarded-For via NUM_PROXIES); rate from
    LOGIN_THROTTLE_RATE, default 5/min."""

    scope = "login"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}
