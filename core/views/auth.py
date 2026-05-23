"""
Phase 2 — Auth API Endpoints

Provides:
- StaffLoginView: POST /api/auth/login — email + password → JWT token pair + user info
- StaffLogoutView: POST /api/auth/logout — blacklist refresh token
- StaffRefreshView: POST /api/auth/refresh — uses simplejwt's built-in TokenRefreshView (wired in urls.py)
"""

import logging

from django.contrib.auth import authenticate
from django.utils import timezone

from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.exceptions import TokenError

from core.authentication import get_staff_token_pair
from core.models import StaffUser
from core.mattermost import MattermostClient, MattermostError

logger = logging.getLogger(__name__)


class StaffLoginView(APIView):
    """
    POST /api/auth/login

    Authenticates a staff user with email + password and returns
    a JWT token pair (access + refresh) along with user profile info.

    In DEBUG mode with DevAutoAuthMiddleware active, the request may
    already be authenticated — in which case we return tokens for
    the already-authenticated user without requiring credentials.
    """

    permission_classes = [AllowAny]

    def post(self, request):
        # ── If already authenticated (e.g. via DevAutoAuthMiddleware) ──
        if request.user.is_authenticated and isinstance(request.user, StaffUser):
            tokens = get_staff_token_pair(request.user)
            # Update last_login
            request.user.last_login = timezone.now()
            request.user.save(update_fields=["last_login"])

            # ── Get Mattermost user token for WebSocket ──
            mm_token = None
            if request.user.mattermost_id:
                try:
                    mm_token = MattermostClient.get_user_token(request.user.mattermost_id)
                except (MattermostError, Exception) as e:
                    logger.warning(f"Failed to get Mattermost token for {request.user.email}: {e}")

            response_data = {
                "access_token": tokens["access_token"],
                "refresh_token": tokens["refresh_token"],
                "user": self._serialize_user(request.user),
            }
            if mm_token:
                response_data["mm_token"] = mm_token

            return Response(response_data)

        # ── Standard email + password authentication ──
        email = request.data.get("email", "").strip().lower()
        password = request.data.get("password", "")

        if not email or not password:
            return Response(
                {"error": "Email and password are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Authenticate against the StaffUser model
        user = authenticate(request, email=email, password=password)

        if user is None:
            return Response(
                {"error": "Invalid email or password."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        if not isinstance(user, StaffUser):
            return Response(
                {"error": "Invalid account type."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        # Check account status
        if user.status == StaffUser.StatusChoices.PENDING:
            return Response(
                {
                    "error": "Your account is pending approval. "
                    "You will receive an email once activated.",
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        if user.status == StaffUser.StatusChoices.DEACTIVATED:
            return Response(
                {
                    "error": "Your account has been deactivated. "
                    "Contact your administrator.",
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        # Generate tokens
        tokens = get_staff_token_pair(user)

        # Update last_login
        user.last_login = timezone.now()
        user.save(update_fields=["last_login"])

        logger.info(f"Staff login: {user.email} ({user.role})")

        # ── Get Mattermost user token for WebSocket ──
        mm_token = None
        if user.mattermost_id:
            try:
                mm_token = MattermostClient.get_user_token(user.mattermost_id)
            except (MattermostError, Exception) as e:
                logger.warning(f"Failed to get Mattermost token for {user.email}: {e}")

        # Store mm_token in localStorage-friendly format
        response_data = {
            "access_token": tokens["access_token"],
            "refresh_token": tokens["refresh_token"],
            "user": self._serialize_user(user),
        }
        if mm_token:
            response_data["mm_token"] = mm_token

        return Response(response_data)

    def _serialize_user(self, user: StaffUser) -> dict:
        """Return a safe user profile dict (no password hash)."""
        return {
            "id": str(user.id),
            "email": user.email,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "role": user.role,
            "company": user.company,
            "status": user.status,
            "full_name": user.full_name,
        }


class StaffLogoutView(APIView):
    """
    POST /api/auth/logout

    Blacklists the provided refresh token so it can no longer be used.
    Requires authentication (the user must be logged in to log out).
    """

    def post(self, request):
        refresh_token_str = request.data.get("refresh_token", "")

        if not refresh_token_str:
            return Response(
                {"error": "refresh_token is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            token = RefreshToken(refresh_token_str)
            token.blacklist()
            logger.info(
                f"Token blacklisted for user: "
                f"{getattr(request.user, 'email', 'unknown')}"
            )
            return Response({"message": "Successfully logged out."})
        except TokenError as e:
            return Response(
                {"error": f"Invalid or expired token: {str(e)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except AttributeError:
            return Response(
                {"error": "Token blacklisting is not enabled. "
                 "Add 'rest_framework_simplejwt.token_blacklist' to INSTALLED_APPS."},
                status=status.HTTP_501_NOT_IMPLEMENTED,
            )
