from rest_framework.permissions import BasePermission
from accounts.enums import RoleChoices




class IsAdminOrSuperAdmin(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and hasattr(user, "role")
            and user.role in [RoleChoices.ADMIN, RoleChoices.SUPER_ADMIN]
        )

from rest_framework.permissions import BasePermission
from accounts.enums import RoleChoices


class IsAdminOnly(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and getattr(user, "role", None) == RoleChoices.ADMIN
        )
