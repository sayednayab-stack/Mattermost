"""
Phase 2 — Staff Password Management Endpoints

Provides:
- SetPasswordView:     POST /api/auth/staff/set-password    — Set password from welcome email link
- PasswordResetView:   POST /api/auth/staff/reset-password  — Request password reset email
"""

import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from core.models import StaffUser, PasswordResetToken
from core.tasks import send_welcome_email, send_password_reset_email

logger = logging.getLogger(__name__)


class SetPasswordView(APIView):
    """
    POST /api/auth/staff/set-password

    Sets the password for a staff account using a token from the welcome email.
    Also activates the account (status → ACTIVE) and marks the token as used.

    Request:
        {
            "token":    "reset_token_from_email",
            "password": "new_secure_password"
        }

    Success response (200):
        { "message": "Password set successfully" }

    Error responses:
        400 — Token is invalid, expired, or already used
        400 — Password does not meet requirements
    """

    permission_classes = [AllowAny]

    def post(self, request):
        token_str = request.data.get("token", "").strip()
        password = request.data.get("password", "")

        if not token_str or not password:
            return Response(
                {"error": "Both 'token' and 'password' are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # ── Validate password length ──
        if len(password) < 8:
            return Response(
                {"error": "Password must be at least 8 characters long."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # ── Find the token ──
        try:
            reset_token = PasswordResetToken.objects.get(token=token_str)
        except PasswordResetToken.DoesNotExist:
            return Response(
                {"error": "Invalid or expired token. Please request a new password reset link."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # ── Check if token is valid ──
        if not reset_token.is_valid:
            if reset_token.used:
                return Response(
                    {"error": "This token has already been used. Please request a new one."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            return Response(
                {"error": "This token has expired. Please request a new password reset link."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # ── Set the password and activate the account ──
        user = reset_token.user
        user.set_password(password)
        user.activate()  # Sets status=ACTIVE and activated_at=now

        # ── Mark token as used ──
        reset_token.mark_used()

        logger.info(f"Password set and account activated for {user.email}")

        return Response({
            "message": "Password set successfully",
            "email": user.email,
        })


class PasswordResetRequestView(APIView):
    """
    POST /api/auth/staff/reset-password

    Requests a password reset email for a staff account.
    Always returns 200 even if the email is not found (security —
    do not reveal whether the email exists in the system).

    Request:
        {
            "email": "sarah.chen@qatar.com"
        }

    Success response (200):
        { "message": "If this email exists a reset link has been sent" }
    """

    permission_classes = [AllowAny]

    def post(self, request):
        email = request.data.get("email", "").strip().lower()

        if not email:
            return Response(
                {"error": "Email is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # ── Find the user (don't reveal if they exist) ──
        user = StaffUser.objects.filter(email=email).first()

        if user and user.status != StaffUser.StatusChoices.DEACTIVATED:
            # Create a password reset token
            token_str = secrets.token_urlsafe(48)
            expires_at = timezone.now() + timedelta(hours=48)

            PasswordResetToken.objects.create(
                user=user,
                token=token_str,
                expires_at=expires_at,
            )

            # Send the reset email (async via Celery, fallback to sync)
            try:
                send_password_reset_email.delay(
                    staff_user_id=str(user.id),
                    reset_token=token_str,
                )
            except Exception as e:
                logger.warning(f"Celery unavailable for password reset email ({e}), sending synchronously")
                send_password_reset_email(
                    staff_user_id=str(user.id),
                    reset_token=token_str,
                )

            logger.info(f"Password reset token created and email queued for {email}")
        else:
            # User not found or deactivated — log but don't reveal
            if user and user.status == StaffUser.StatusChoices.DEACTIVATED:
                logger.info(f"Password reset requested for deactivated account: {email}")
            else:
                logger.info(f"Password reset requested for unknown email: {email}")

        # Always return 200 — don't reveal if email exists
        return Response({
            "message": "If this email exists a reset link has been sent",
        })
