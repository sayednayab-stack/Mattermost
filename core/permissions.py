"""
Phase 3 — RBAC Permission System

Provides:
- ROLE_PERMISSIONS: Dictionary defining permissions per role
- DRF permission classes (HasRole, HasPermission, HasChannelAccess, IsPaxUser, IsAccountActive)
- Helper functions for programmatic permission checks
"""
from rest_framework.permissions import BasePermission, SAFE_METHODS

# ── ROLE PERMISSION MAP ──────────────────────────────────
# Defines exactly which channel_types and capabilities each role has.

ROLE_PERMISSIONS = {
    "REZOLV_OPS": {
        "channel_types": [
            "OPS_AIRLINE",
            "OPS_HOTEL",
            "OPS_TRANSPORT",
            "OPS_CREW",
            "PAX",
            "BROADCAST",
        ],
        "can_broadcast": True,
        "can_view_all_pax": True,
        "can_delete_messages": True,
        "can_create_events": True,
        "can_manage_staff": True,
        "can_view_audit_log": True,
    },
    "AIRLINE_OCC": {
        "channel_types": ["OPS_AIRLINE", "OPS_CREW", "PAX"],
        "can_broadcast": True,  # airline PAX only
        "can_view_all_pax": False,
        "can_delete_messages": False,
        "can_create_events": False,
        "can_manage_staff": False,
        "can_view_audit_log": False,
    },
    "HOTEL": {
        "channel_types": ["OPS_HOTEL"],
        "can_broadcast": False,
        "can_view_all_pax": False,
        "can_delete_messages": False,
        "can_create_events": False,
        "can_manage_staff": False,
        "can_view_audit_log": False,
    },
    "TRANSPORT": {
        "channel_types": ["OPS_TRANSPORT"],
        "can_broadcast": False,
        "can_view_all_pax": False,
        "can_delete_messages": False,
        "can_create_events": False,
        "can_manage_staff": False,
        "can_view_audit_log": False,
    },
    "CREW": {
        "channel_types": ["OPS_CREW"],
        "can_broadcast": False,
        "can_view_all_pax": False,
        "can_delete_messages": False,
        "can_create_events": False,
        "can_manage_staff": False,
        "can_view_audit_log": False,
    },
    "PAX": {
        "channel_types": ["PAX"],  # own thread only
        "can_broadcast": False,
        "can_view_all_pax": False,
        "can_delete_messages": False,
        "can_create_events": False,
        "can_manage_staff": False,
        "can_view_audit_log": False,
    },
}

# ── HELPER FUNCTIONS ─────────────────────────────────────

def get_role_permissions(role: str) -> dict:
    """Return the permission dict for a given role, or empty dict if unknown."""
    return ROLE_PERMISSIONS.get(role, {})


def role_has_permission(role: str, permission: str) -> bool:
    """Check if a role has a specific boolean permission (e.g. 'can_broadcast')."""
    perms = get_role_permissions(role)
    return perms.get(permission, False)


def role_has_channel_access(role: str, channel_type: str) -> bool:
    """Check if a role is allowed to access a given channel_type."""
    perms = get_role_permissions(role)
    allowed_channels = perms.get("channel_types", [])
    return channel_type in allowed_channels


def get_allowed_channel_types(role: str) -> list:
    """Return the list of channel types a role can access."""
    perms = get_role_permissions(role)
    return perms.get("channel_types", [])


# ── DRF PERMISSION CLASSES ───────────────────────────────

class IsAccountActive(BasePermission):
    """
    Ensures the user's account status is ACTIVE.
    Staff accounts must not be PENDING or DEACTIVATED.
    """

    message = "Your account is not active."

    def has_permission(self, request, view):
        user = request.user
        if user is None or not user.is_authenticated:
            return False
        # PAX users (PaxSession) don't have a status field in the same way
        if hasattr(user, "status"):
            if user.status == "PENDING":
                self.message = "Your account is pending approval. You will receive an email once activated."
                return False
            if user.status == "DEACTIVATED":
                self.message = "Your account has been deactivated. Contact your administrator."
                return False
        return True


class HasRole(BasePermission):
    """
    Checks that the authenticated user has one of the allowed roles.

    Usage in view:
        permission_classes = [HasRole]
        has_role_allowed_roles = ['REZOLV_OPS', 'AIRLINE_OCC']
    """

    message = "You do not have permission to perform this action."

    def has_permission(self, request, view):
        user = request.user
        if user is None or not user.is_authenticated:
            return False

        allowed_roles = getattr(view, "has_role_allowed_roles", None)
        if allowed_roles is None:
            return True  # no restriction set

        user_role = getattr(user, "role", None)
        if user_role is None:
            return False

        if user_role not in allowed_roles:
            self.message = f"Access denied. Required role(s): {', '.join(allowed_roles)}"
            return False

        return True


class HasPermission(BasePermission):
    """
    Checks that the authenticated user's role has a specific permission.

    Usage in view:
        permission_classes = [HasPermission]
        has_permission_required = 'can_broadcast'
    """

    message = "You do not have the required permission."

    def has_permission(self, request, view):
        user = request.user
        if user is None or not user.is_authenticated:
            return False

        required_perm = getattr(view, "has_permission_required", None)
        if required_perm is None:
            return True

        user_role = getattr(user, "role", None)
        if user_role is None:
            return False

        if not role_has_permission(user_role, required_perm):
            self.message = f"You do not have the '{required_perm}' permission."
            return False

        return True


class HasChannelAccess(BasePermission):
    """
    Checks that the authenticated user's role has access to a specific channel type.

    Usage in view:
        permission_classes = [HasChannelAccess]
        has_channel_access_required = 'OPS_HOTEL'

    The channel_type can also be pulled from request data/params via a callable.
    """

    message = "You do not have access to this channel."

    def has_permission(self, request, view):
        user = request.user
        if user is None or not user.is_authenticated:
            return False

        required_channel_type = getattr(view, "has_channel_access_required", None)
        if required_channel_type is None:
            return True

        user_role = getattr(user, "role", None)
        if user_role is None:
            return False

        if not role_has_channel_access(user_role, required_channel_type):
            self.message = "You do not have permission to access this channel."
            return False

        return True


class IsPaxUser(BasePermission):
    """
    Allows access only to PAX users (PaxSession instances).
    Staff users are denied.
    """

    message = "This endpoint is only for passengers."

    def has_permission(self, request, view):
        user = request.user
        if user is None or not user.is_authenticated:
            return False
        # PAX users are PaxSession instances; staff are StaffUser instances
        from .models import PaxSession
        return isinstance(user, PaxSession)


class IsStaffUser(BasePermission):
    """
    Allows access only to staff users (StaffUser instances).
    PAX users are denied.
    """

    message = "This endpoint is only for staff members."

    def has_permission(self, request, view):
        user = request.user
        if user is None or not user.is_authenticated:
            return False
        from .models import StaffUser
        return isinstance(user, StaffUser)


class IsAccountNotPending(BasePermission):
    """
    Denies access to accounts with PENDING status.
    Used on login endpoint to return a specific error.
    """

    message = "Your account is pending approval."

    def has_permission(self, request, view):
        user = request.user
        if user is None or not user.is_authenticated:
            return True  # let other checks handle unauthenticated
        if hasattr(user, "status") and user.status == "PENDING":
            return False
        return True



