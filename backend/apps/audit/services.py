from .models import AuditLog

# BR-36: these never reach the audit log, at any nesting level.
_SENSITIVE_SUBSTRINGS = ("password", "token", "secret")
_SENSITIVE_KEYS = {"access", "refresh", "cv", "file", "content", "file_content"}
# Flags whose names match the patterns above but hold no secret.
_SAFE_KEYS = {"must_change_password"}


def _is_sensitive(key) -> bool:
    k = str(key).lower()
    if k in _SAFE_KEYS:
        return False
    return k in _SENSITIVE_KEYS or any(s in k for s in _SENSITIVE_SUBSTRINGS)


def scrub(value):
    """Recursively drop sensitive keys from dicts (and dicts inside lists)."""
    if isinstance(value, dict):
        return {k: scrub(v) for k, v in value.items() if not _is_sensitive(k)}
    if isinstance(value, (list, tuple)):
        return [scrub(v) for v in value]
    return value


def log_action(*, actor, action: str, entity: str, entity_id="", changes=None, ip=None) -> AuditLog:
    """Append one audit entry. `actor` may be None (anonymous, e.g. a failed login)."""
    if actor is not None and not getattr(actor, "is_authenticated", False):
        actor = None
    return AuditLog.objects.create(
        actor=actor,
        action=action,
        entity=entity,
        entity_id="" if entity_id in (None, "") else str(entity_id),
        changes=scrub(changes or {}),
        ip=ip,
    )
