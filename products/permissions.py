from rest_framework.permissions import BasePermission
from accounts.enums import RoleChoices


class IsAdminOnly(BasePermission):
    message = "Only admin can perform this action."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and getattr(user, "role", None) == RoleChoices.ADMIN
        )


class IsStaffOrAdmin(BasePermission):
    message = "Only staff or admin can access this resource."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and getattr(user, "role", None) in [RoleChoices.STAFF, RoleChoices.ADMIN]
        )

class IsSuperAdmin(BasePermission):
    message = "Only super admin can perform this action."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and getattr(user, "role", None) == RoleChoices.SUPER_ADMIN
        )