from apps.core.permissions import PasswordChangeNotRequired

from .models import Role


class RolePermission(PasswordChangeNotRequired):
    """Authenticated + password-change gate + role in `roles`. Wrong role → 403 `forbidden`
    (BR-33). Not authenticated → 401."""

    roles: tuple[str, ...] = ()
    message = "You do not have permission to perform this action."
    code = "forbidden"

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        super().has_permission(request, view)
        return user.role in self.roles


def HasRole(*roles: str) -> type[RolePermission]:  # noqa: N802 - reads like a class
    """Usage: permission_classes = [HasRole(Role.HR_ADMIN, Role.PAYROLL_OFFICER)]."""
    unknown = set(roles) - set(Role.values)
    if unknown:
        raise ValueError(f"Unknown roles: {sorted(unknown)}")
    name = "HasRole_" + "_".join(roles)
    return type(name, (RolePermission,), {"roles": tuple(roles)})


IsHRAdmin = HasRole(Role.HR_ADMIN)
