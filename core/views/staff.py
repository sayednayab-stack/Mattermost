"""
Phase 2 — Staff CRUD API Endpoints

Provides:
- StaffCreateView:  POST   /api/staff        — Create staff user (REZOLV_OPS only)
- StaffListView:    GET    /api/staff        — List all staff users
- StaffDetailView:  GET    /api/staff/{id}   — Get staff user detail
                    PUT    /api/staff/{id}   — Update staff user (REZOLV_OPS only)
                    DELETE /api/staff/{id}   — Deactivate staff user (REZOLV_OPS only)
"""

import secrets
import logging
from datetime import timedelta

from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from core.authentication import StaffJWTAuthentication
from core.models import StaffUser, PasswordResetToken
from core.permissions import IsAccountActive, HasRole, HasPermission, role_has_permission
from core.mattermost import MattermostClient, MattermostError
from core.tasks import send_welcome_email

logger = logging.getLogger(__name__)


class StaffCreateView(APIView):
    """
    POST /api/staff

    Creates a new staff user with the provided details.
    Only REZOLV_OPS users with can_manage_staff permission can create staff.
    Optionally provisions a Mattermost account for the new user.
    """

    authentication_classes = [StaffJWTAuthentication]
    permission_classes = [IsAccountActive, HasRole, HasPermission]
    has_role_allowed_roles = ["REZOLV_OPS"]
    has_permission_required = "can_manage_staff"

    def post(self, request):
        serializer = CreateStaffSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {"error": "Validation failed", "detail": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        data = serializer.validated_data

        # Check for existing user with same email
        if StaffUser.objects.filter(email=data["email"]).exists():
            return Response(
                {"error": "A user with this email already exists."},
                status=status.HTTP_409_CONFLICT,
            )

        # Create the staff user
        user = StaffUser(
            email=data["email"],
            first_name=data["first_name"],
            last_name=data["last_name"],
            role=data["role"],
            company=data["company"],
            status=StaffUser.StatusChoices.PENDING,
            invited_by=request.user if isinstance(request.user, StaffUser) else None,
        )
        user.set_password(data["password"])
        user.save()

        logger.info(
            f"Staff user created: {user.email} ({user.role}) "
            f"by {getattr(request.user, 'email', 'unknown')}"
        )

        # ── Generate password reset token and send welcome email ──
        token_str = secrets.token_urlsafe(48)
        expires_at = timezone.now() + timedelta(hours=48)

        PasswordResetToken.objects.create(
            user=user,
            token=token_str,
            expires_at=expires_at,
        )

        # Send welcome email asynchronously (Celery task)
        send_welcome_email.delay(
            staff_user_id=str(user.id),
            reset_token=token_str,
        )

        # Optionally provision Mattermost account
        mm_provisioned = False
        mm_error = None
        if data.get("provision_mattermost", True):
            try:
                mm_id = MattermostClient.create_user(
                    email=user.email,
                    username=user.email.split("@")[0],
                    first_name=user.first_name,
                    last_name=user.last_name,
                )
                user.mattermost_id = mm_id
                user.save(update_fields=["mattermost_id"])
                mm_provisioned = True
            except MattermostError as e:
                mm_error = str(e)
                logger.warning(f"Mattermost provisioning failed for {user.email}: {e}")

        return Response(
            {
                "user": self._serialize_user(user),
                "mattermost_provisioned": mm_provisioned,
                "mattermost_error": mm_error,
            },
            status=status.HTTP_201_CREATED,
        )

    def _serialize_user(self, user: StaffUser) -> dict:
        return {
            "id": str(user.id),
            "email": user.email,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "role": user.role,
            "company": user.company,
            "status": user.status,
            "full_name": user.full_name,
            "invited_by": (
                {"id": str(user.invited_by.id), "email": user.invited_by.email}
                if user.invited_by
                else None
            ),
            "created_at": user.created_at.isoformat() if user.created_at else None,
        }


class StaffListView(APIView):
    """
    GET /api/staff

    Returns a paginated list of all staff users.
    Available to any authenticated staff user.
    """

    authentication_classes = [StaffJWTAuthentication]
    permission_classes = [IsAccountActive]

    def get(self, request):
        # Query params
        role_filter = request.query_params.get("role", "")
        status_filter = request.query_params.get("status", "")
        page = int(request.query_params.get("page", 0))
        per_page = int(request.query_params.get("per_page", 50))

        # Clamp pagination
        per_page = max(1, min(per_page, 200))
        page = max(0, page)

        queryset = StaffUser.objects.all()

        if role_filter:
            queryset = queryset.filter(role=role_filter)
        if status_filter:
            queryset = queryset.filter(status=status_filter)

        # Order by created_at desc
        queryset = queryset.order_by("-created_at")

        total = queryset.count()
        start = page * per_page
        end = start + per_page
        users_page = queryset[start:end]

        return Response(
            {
                "users": [self._serialize_user(u) for u in users_page],
                "total": total,
                "page": page,
                "per_page": per_page,
                "has_more": end < total,
            }
        )

    def _serialize_user(self, user: StaffUser) -> dict:
        return {
            "id": str(user.id),
            "email": user.email,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "role": user.role,
            "company": user.company,
            "status": user.status,
            "full_name": user.full_name,
            "mattermost_id": user.mattermost_id,
            "invited_by": (
                {"id": str(user.invited_by.id), "email": user.invited_by.email}
                if user.invited_by
                else None
            ),
            "last_login": user.last_login.isoformat() if user.last_login else None,
            "created_at": user.created_at.isoformat() if user.created_at else None,
        }


class StaffDetailView(APIView):
    """
    GET /api/staff/{id}      — Get staff user detail
    PUT /api/staff/{id}      — Update staff user fields
    DELETE /api/staff/{id}   — Deactivate staff user
    """

    authentication_classes = [StaffJWTAuthentication]
    permission_classes = [IsAccountActive]

    def get(self, request, staff_id):
        """Return full staff user detail."""
        try:
            user = StaffUser.objects.get(id=staff_id)
        except StaffUser.DoesNotExist:
            return Response(
                {"error": "Staff user not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response({"user": self._serialize_user(user)})

    def put(self, request, staff_id):
        """Update staff user fields. Only REZOLV_OPS with can_manage_staff can update."""
        # Permission check
        if not self._can_manage(request.user):
            return Response(
                {"error": "You do not have permission to update staff users."},
                status=status.HTTP_403_FORBIDDEN,
            )

        try:
            user = StaffUser.objects.get(id=staff_id)
        except StaffUser.DoesNotExist:
            return Response(
                {"error": "Staff user not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Validate input
        serializer = UpdateStaffSerializer(data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(
                {"error": "Validation failed", "detail": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        data = serializer.validated_data
        changed_fields = []

        # Update simple fields
        for field in ("first_name", "last_name", "company", "role", "status"):
            if field in data:
                setattr(user, field, data[field])
                changed_fields.append(field)

        # Update password if provided
        if "password" in data and data["password"]:
            user.set_password(data["password"])
            changed_fields.append("password")

        if changed_fields:
            user.save(update_fields=changed_fields)
            logger.info(
                f"Staff user updated: {user.email} — fields: {', '.join(changed_fields)} "
                f"by {getattr(request.user, 'email', 'unknown')}"
            )

        return Response(
            {
                "message": "Staff user updated.",
                "updated_fields": changed_fields,
                "user": self._serialize_user(user),
            }
        )

    def delete(self, request, staff_id):
        """Deactivate (soft-delete) a staff user. Only REZOLV_OPS with can_manage_staff."""
        if not self._can_manage(request.user):
            return Response(
                {"error": "You do not have permission to deactivate staff users."},
                status=status.HTTP_403_FORBIDDEN,
            )

        try:
            user = StaffUser.objects.get(id=staff_id)
        except StaffUser.DoesNotExist:
            return Response(
                {"error": "Staff user not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Prevent self-deactivation
        if str(user.id) == str(request.user.id):
            return Response(
                {"error": "You cannot deactivate your own account."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user.deactivate()
        logger.info(
            f"Staff user deactivated: {user.email} "
            f"by {getattr(request.user, 'email', 'unknown')}"
        )

        return Response(
            {
                "message": f"Staff user {user.email} has been deactivated.",
                "user": self._serialize_user(user),
            }
        )

    def _can_manage(self, user) -> bool:
        """Check if user has REZOLV_OPS role and can_manage_staff permission."""
        if not isinstance(user, StaffUser):
            return False
        if user.status != StaffUser.StatusChoices.ACTIVE:
            return False
        return role_has_permission(user.role, "can_manage_staff")

    def _serialize_user(self, user: StaffUser) -> dict:
        return {
            "id": str(user.id),
            "email": user.email,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "role": user.role,
            "company": user.company,
            "status": user.status,
            "full_name": user.full_name,
            "mattermost_id": user.mattermost_id,
            "invited_by": (
                {"id": str(user.invited_by.id), "email": user.invited_by.email}
                if user.invited_by
                else None
            ),
            "last_login": user.last_login.isoformat() if user.last_login else None,
            "activated_at": user.activated_at.isoformat() if user.activated_at else None,
            "created_at": user.created_at.isoformat() if user.created_at else None,
        }


# ── Inline serializers (kept in-file to avoid circular imports) ──

from rest_framework import serializers


class CreateStaffSerializer(serializers.Serializer):
    """Validates POST /api/staff request body."""

    email = serializers.EmailField(
        help_text="Staff user's email address (used as username)."
    )
    first_name = serializers.CharField(
        max_length=100,
        help_text="User's first name.",
    )
    last_name = serializers.CharField(
        max_length=100,
        help_text="User's last name.",
    )
    role = serializers.ChoiceField(
        choices=[c.value for c in StaffUser.RoleChoices],
        help_text="Staff role assignment.",
    )
    company = serializers.CharField(
        max_length=200,
        help_text="Company or organization name.",
    )
    password = serializers.CharField(
        min_length=8,
        max_length=128,
        write_only=True,
        help_text="Initial password (min 8 characters).",
    )
    provision_mattermost = serializers.BooleanField(
        default=True,
        required=False,
        help_text="Whether to auto-provision a Mattermost account.",
    )


class UpdateStaffSerializer(serializers.Serializer):
    """Validates PUT /api/staff/{id} request body. All fields optional."""

    first_name = serializers.CharField(
        max_length=100, required=False,
        help_text="Updated first name.",
    )
    last_name = serializers.CharField(
        max_length=100, required=False,
        help_text="Updated last name.",
    )
    company = serializers.CharField(
        max_length=200, required=False,
        help_text="Updated company name.",
    )
    role = serializers.ChoiceField(
        choices=[c.value for c in StaffUser.RoleChoices],
        required=False,
        help_text="Updated staff role.",
    )
    status = serializers.ChoiceField(
        choices=[c.value for c in StaffUser.StatusChoices],
        required=False,
        help_text="Updated account status.",
    )
    password = serializers.CharField(
        min_length=8, max_length=128, required=False,
        write_only=True,
        help_text="New password (min 8 characters).",
    )
