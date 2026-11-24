"""Single error format for the whole API (SPEC §8):

    {"error": {"code": "...", "message": "...", "fields": {...}}}
"""

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.db import DatabaseError
from django.http import Http404
from rest_framework import exceptions, status
from rest_framework.views import exception_handler as drf_exception_handler


class BusinessRuleError(exceptions.APIException):
    """A business rule (BR-xx) was violated. Defaults to 409 Conflict."""

    status_code = status.HTTP_409_CONFLICT
    default_code = "business_rule_violation"
    default_detail = "Business rule violated."

    def __init__(self, code: str, message: str, fields: dict | None = None, status: int = 409):
        self.code = code
        self.message = message
        self.fields = fields or {}
        self.status_code = status
        super().__init__(detail=message, code=code)


# DRF default codes → the codes used in the spec.
_CODE_ALIASES = {
    "permission_denied": "forbidden",
    "invalid": "validation_error",
}


def _code_and_message(exc: exceptions.APIException) -> tuple[str, str]:
    detail = exc.detail
    if isinstance(detail, dict):
        # e.g. simplejwt InvalidToken: {"detail": ..., "code": ..., "messages": [...]}
        message = str(detail.get("detail", exc.default_detail))
        code = str(detail.get("code") or exc.default_code)
    elif isinstance(detail, list):
        message = str(detail[0]) if detail else str(exc.default_detail)
        code = getattr(detail[0], "code", None) if detail else None
        code = code or exc.default_code
    else:
        message = str(detail)
        code = getattr(detail, "code", None) or exc.default_code
    return _CODE_ALIASES.get(code, code), message


# Business-rule errors raised by PostgreSQL triggers (RAISE EXCEPTION '<code>: ...'), the last line
# of defence behind the service and model checks. Any other database error stays a 500.
DB_RULE_CODES = {
    "payroll_locked": "This payroll period is approved and locked; it cannot be changed.",
    "company_mismatch": "The records involved belong to different companies.",
}


def business_rule_from_db_error(exc) -> "BusinessRuleError | None":
    if not isinstance(exc, DatabaseError):
        return None
    text = str(exc)
    for code, message in DB_RULE_CODES.items():
        if text.lstrip().startswith(f"{code}:"):
            return BusinessRuleError(code, message)
    return None


def exception_handler(exc, context):
    db_rule = business_rule_from_db_error(exc)
    if db_rule is not None:
        exc = db_rule
    if isinstance(exc, Http404):
        exc = exceptions.NotFound()
    elif isinstance(exc, DjangoPermissionDenied):
        exc = exceptions.PermissionDenied()

    response = drf_exception_handler(exc, context)
    if response is None:
        return None  # unhandled → Django's 500

    if isinstance(exc, BusinessRuleError):
        body = {"code": exc.code, "message": exc.message, "fields": exc.fields}
    elif isinstance(exc, exceptions.ValidationError):
        detail = exc.detail
        fields = detail if isinstance(detail, dict) else {"non_field_errors": detail}
        body = {
            "code": "validation_error",
            "message": "Some fields are invalid.",
            "fields": fields,
        }
    else:
        code, message = _code_and_message(exc)
        body = {"code": code, "message": message, "fields": {}}

    response.data = {"error": body}
    return response
