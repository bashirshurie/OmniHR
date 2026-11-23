from rest_framework.throttling import SimpleRateThrottle


class PublicApplyRateThrottle(SimpleRateThrottle):
    """SPEC §7: public applications, 10 per hour per client IP."""

    scope = "public_apply"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}
