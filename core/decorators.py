"""
Convenience decorators for RBAC permission checks on DRF views.

These decorators set view attributes that are consumed by the DRF permission
classes defined in core.permissions.

Examples:
    @require_role(["REZOLV_OPS"])
    def admin_only_view(request): ...

    @require_permission("can_broadcast")
    def send_broadcast(request): ...

    @require_channel_access("OPS_HOTEL")
    def post_to_hotel_channel(request): ...
"""
from functools import wraps
from rest_framework import status
from rest_framework.response import Response
from rest_framework.exceptions import PermissionDenied


def require_role(allowed_roles):
    """
    Decorator that restricts access to users with one of the specified roles.

    Must always be called with parentheses and a list of roles:

    Usage:
        @require_role(["REZOLV_OPS"])
        def my_view(request): ...

        @method_decorator(require_role(["REZOLV_OPS", "AIRLINE_OCC"]), name='post')
        class MyView(APIView): ...
    """
    def decorator(view_func):
        @wraps(view_func)
        def wrapper(view_instance, request, *args, **kwargs):
            user = request.user
            if not user or not user.is_authenticated:
                raise PermissionDenied("Authentication required.")

            user_role = getattr(user, "role", None)
            if user_role is None or user_role not in allowed_roles:
                raise PermissionDenied(
                    f"Access denied. Required role(s): {', '.join(allowed_roles)}"
                )
            return view_func(view_instance, request, *args, **kwargs)

        wrapper.has_role_allowed_roles = allowed_roles
        return wrapper

    return decorator


def require_permission(permission_name):
    """
    Decorator that checks if the authenticated user's role has a specific permission.

    Usage:
        @require_permission("can_broadcast")
        def send_broadcast(request): ...
    """
    from .permissions import role_has_permission

    def decorator(view_func):
        @wraps(view_func)
        def wrapper(view_instance, request, *args, **kwargs):
            user = request.user
            if not user or not user.is_authenticated:
                raise PermissionDenied("Authentication required.")

            user_role = getattr(user, "role", None)
            if user_role is None or not role_has_permission(user_role, permission_name):
                raise PermissionDenied(
                    f"You do not have the '{permission_name}' permission."
                )
            return view_func(view_instance, request, *args, **kwargs)

        wrapper.has_permission_required = permission_name
        return wrapper

    return decorator


def require_channel_access(channel_type):
    """
    Decorator that checks if the authenticated user's role can access a given channel type.

    Usage:
        @require_channel_access("OPS_HOTEL")
        def post_to_hotel_channel(request): ...
    """
    from .permissions import role_has_channel_access

    def decorator(view_func):
        @wraps(view_func)
        def wrapper(view_instance, request, *args, **kwargs):
            user = request.user
            if not user or not user.is_authenticated:
                raise PermissionDenied("Authentication required.")

            user_role = getattr(user, "role", None)
            if user_role is None or not role_has_channel_access(user_role, channel_type):
                raise PermissionDenied(
                    "You do not have permission to access this channel."
                )
            return view_func(view_instance, request, *args, **kwargs)

        wrapper.has_channel_access_required = channel_type
        return wrapper

    return decorator
