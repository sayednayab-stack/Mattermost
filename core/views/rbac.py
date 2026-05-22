"""
Phase 3 — RBAC Admin API Endpoints

Provides:
- RoleListView:      GET    /api/rbac/roles           — List all roles with permissions
- PermissionCheckView: POST  /api/rbac/check          — Check if role/user has a permission
- UserRoleAssignView: PUT    /api/rbac/users/{id}/role — Assign role to user (REZOLV_OPS only)
"""

import logging

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from core.authentication import StaffJWTAuthentication
from core.models import StaffUser
from core.permissions import (
    IsAccountActive,
    HasRole,
    HasPermission,
    ROLE_PERMISSIONS,
    get_role_permissions,
    role_has_permission,
    role_has_channel_access,
    get_allowed_channel_types,
)
from core.mattermost import provision_staff_on_login
from core.serializers import PermissionCheckSerializer, RoleAssignSerializer

logger = logging.getLogger(__name__)

# ── Role display names (from StaffUser.RoleChoices) ──
ROLE_DISPLAY_NAMES = {
    choice.value: choice.label
    for choice in StaffUser.RoleChoices
}

# All known permission keys in the system
ALL_PERMISSIONS = [
    "can_broadcast",
    "can_view_all_pax",
    "can_delete_messages",
    "can_create_events",
    "can_manage_staff",
    "can_view_audit_log",
]


class RoleListView(APIView):
    """
    GET /api/rbac/roles

    Returns the complete role hierarchy with all permissions and channel access.
    Available to any authenticated staff user.
    """

    authentication_classes = [StaffJWTAuthentication]
    permission_classes = [IsAccountActive]

    def get(self, request):
        roles = []
        for role_key, perms in ROLE_PERMISSIONS.items():
            channel_types = perms.get("channel_types", [])
            boolean_perms = {
                p: perms.get(p, False) for p in ALL_PERMISSIONS
            }

            roles.append({
                "role": role_key,
                "display_name": ROLE_DISPLAY_NAMES.get(role_key, role_key),
                "channel_types": channel_types,
                "channel_types_count": len(channel_types),
                "permissions": boolean_perms,
                "permissions_count": sum(1 for v in boolean_perms.values() if v),
            })

        return Response({
            "roles": roles,
            "total_roles": len(roles),
            "all_permissions": ALL_PERMISSIONS,
        })


class PermissionCheckView(APIView):
    """
    POST /api/rbac/check

    Checks whether a specific role (or a user's role) has a given
    permission or channel access.

    Request body (check by role):
        { "role": "REZOLV_OPS", "permission": "can_broadcast" }

    Request body (check by user):
        { "user_id": "<uuid>", "permission": "can_broadcast" }

    Request body (check channel access):
        { "role": "HOTEL", "channel_type": "OPS_HOTEL" }

    Available to any authenticated staff user.
    """

    authentication_classes = [StaffJWTAuthentication]
    permission_classes = [IsAccountActive]

    def post(self, request):
        # Validate with serializer
        serializer = PermissionCheckSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {"error": "Validation failed", "detail": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        data = serializer.validated_data
        role = data.get("role", "") or request.data.get("role", "").upper()
        user_id = data.get("user_id", "")
        permission = data.get("permission", "")
        channel_type = data.get("channel_type", "")

        # Resolve the role — either directly provided or from a user
        if user_id:
            try:
                user = StaffUser.objects.get(id=user_id)
            except StaffUser.DoesNotExist:
                return Response(
                    {"error": "Staff user not found."},
                    status=status.HTTP_404_NOT_FOUND,
                )
            role = user.role
        elif not role:
            return Response(
                {"error": "Either 'role' or 'user_id' is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Validate role exists
        if role not in ROLE_PERMISSIONS:
            return Response(
                {"error": f"Unknown role: {role}. Valid roles: {', '.join(ROLE_PERMISSIONS.keys())}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Build response
        role_perms = get_role_permissions(role)
        result = {
            "role": role,
            "display_name": ROLE_DISPLAY_NAMES.get(role, role),
            "permissions": {p: role_perms.get(p, False) for p in ALL_PERMISSIONS},
            "channel_types": role_perms.get("channel_types", []),
        }

        # Specific permission check
        if permission:
            if permission not in ALL_PERMISSIONS:
                return Response(
                    {
                        "error": f"Unknown permission: {permission}.",
                        "valid_permissions": ALL_PERMISSIONS,
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            granted = role_has_permission(role, permission)
            result["check"] = {
                "permission": permission,
                "granted": granted,
            }

        # Specific channel type check
        if channel_type:
            has_access = role_has_channel_access(role, channel_type)
            result["channel_check"] = {
                "channel_type": channel_type,
                "granted": has_access,
            }

        # Include user info if resolved from user_id
        if user_id:
            result["user"] = {
                "id": str(user.id),
                "email": user.email,
                "full_name": user.full_name,
                "current_role": user.role,
            }

        return Response(result)


class UserRoleAssignView(APIView):
    """
    PUT /api/rbac/users/{id}/role

    Assigns a new role to a staff user.
    Only REZOLV_OPS users with can_manage_staff permission can assign roles.

    Request body:
        { "role": "AIRLINE_OCC" }

    Optionally re-provisions Mattermost channel memberships for the new role.
    """

    authentication_classes = [StaffJWTAuthentication]
    permission_classes = [IsAccountActive, HasRole, HasPermission]
    has_role_allowed_roles = ["REZOLV_OPS"]
    has_permission_required = "can_manage_staff"

    def put(self, request, user_id):
        # Validate with serializer
        serializer = RoleAssignSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {"error": "Validation failed", "detail": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        data = serializer.validated_data
        new_role = data["role"]

        # Fetch user
        try:
            user = StaffUser.objects.get(id=user_id)
        except StaffUser.DoesNotExist:
            return Response(
                {"error": "Staff user not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        old_role = user.role

        # Prevent changing own role (must use a different admin)
        if str(user.id) == str(request.user.id):
            return Response(
                {"error": "You cannot change your own role. Ask another admin."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Update role
        user.role = new_role
        user.save(update_fields=["role"])

        logger.info(
            f"Staff user role changed: {user.email} "
            f"({old_role} → {new_role}) "
            f"by {getattr(request.user, 'email', 'unknown')}"
        )

        # Optionally re-provision Mattermost channels for new role
        re_provision = data.get("re_provision_mattermost", False)
        mm_provisioned = False
        mm_error = None

        if re_provision and user.mattermost_id:
            try:
                provision_staff_on_login(user)
                mm_provisioned = True
            except Exception as e:
                mm_error = str(e)
                logger.warning(
                    f"Mattermost re-provisioning failed for {user.email}: {e}"
                )

        return Response({
            "message": f"Role updated for {user.email}: {old_role} → {new_role}",
            "user": {
                "id": str(user.id),
                "email": user.email,
                "full_name": user.full_name,
                "old_role": old_role,
                "new_role": new_role,
            },
            "mattermost_re_provisioned": mm_provisioned,
            "mattermost_error": mm_error,
        })
