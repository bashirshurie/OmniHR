from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import BasePermission


class PasswordChangeNotRequired(BasePermission):
    """BR-34: while must_change_password is set, block every endpoint except those
    that set `allow_password_change_pending = True` (me, change-password, logout).

    It is in DEFAULT_PERMISSION_CLASSES, and every role permission subclasses it, so a view
    that overrides permission_classes keeps the gate (enforced by tests/test_permission_gate.py).
    """

    def has_permission(self, request, view):
        user = request.user
        if (
            user
            and user.is_authenticated
            and getattr(user, "must_change_password", False)
            and not getattr(view, "allow_password_change_pending", False)
        ):
            raise PermissionDenied(
                detail="You must change your password before continuing.",
                code="password_change_required",
            )
        return True
