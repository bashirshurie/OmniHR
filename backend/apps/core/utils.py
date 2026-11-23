import ipaddress

from rest_framework.throttling import BaseThrottle


def client_ip(request) -> str | None:
    """Client IP, using the same rule as the throttles (REST_FRAMEWORK["NUM_PROXIES"]:
    the address Nginx appended to X-Forwarded-For). Returns None if it is not a valid IP."""
    ident = BaseThrottle().get_ident(request)
    try:
        return str(ipaddress.ip_address(ident.strip()))
    except (ValueError, AttributeError):
        return None
