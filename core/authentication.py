"""
Custom authentication for the Rezolv platform.

Provides:
- StaffJWTAuthentication: Extends simplejwt's JWTAuthentication with status checks
- PaxJWTAuthentication: Validates PAX-specific JWT tokens and returns PaxSession
- get_pax_token(): Helper to generate PAX tokens
"""
import uuid
from datetime import timedelta
from django.conf import settings
from django.utils import timezone
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.tokens import AccessToken
from .models import StaffUser, PaxSession


class DevAuthentication(BaseAuthentication):
    """
    Development-only authentication that auto-authenticates as the
    dev admin superuser when DEBUG=True.

    Must be listed FIRST in DEFAULT_AUTHENTICATION_CLASSES so it runs
    before JWTAuthentication. In DEBUG mode it short-circuits and returns
    the dev admin user, allowing all API views to work without tokens.
    In production (DEBUG=False), returns None so fallback auth runs.
    """

    keyword = "Dev"

    def authenticate(self, request):
        if not settings.DEBUG:
            return None

        # Check if the middleware already authenticated the user
        # (request._request is the original Django HttpRequest)
        django_req = request._request
        if hasattr(django_req, "dev_auto_auth") and django_req.dev_auto_auth:
            return (django_req.user, None)

        # Otherwise, look up or create the dev admin
        user = self._get_dev_admin()
        return (user, None)

    def _get_dev_admin(self):
        """Get or create the dev admin superuser."""
        from core.middleware import DevAutoAuthMiddleware
        return DevAutoAuthMiddleware()._get_dev_admin()

    def authenticate_header(self, request):
        return 'Dev realm="api"'


class StaffJWTAuthentication(JWTAuthentication):
    """
    Extends simplejwt's JWTAuthentication to:
    - Return StaffUser instances only (not PaxSession)
    - Reject DEACTIVATED accounts
    - Fall back to DevAuthentication when DEBUG=True (dev mode)
    """

    def authenticate(self, request):
        """
        In DEBUG mode, try DevAuthentication first so the dev admin
        user can access all staff views without a JWT token.
        In production, only JWT authentication is used.
        """
        if settings.DEBUG:
            dev_auth = DevAuthentication()
            result = dev_auth.authenticate(request)
            if result is not None:
                return result
        return super().authenticate(request)

    def get_user(self, validated_token):
        try:
            user = super().get_user(validated_token)
        except Exception:
            raise AuthenticationFailed("Invalid token", code="token_invalid")

        if not isinstance(user, StaffUser):
            raise AuthenticationFailed("Invalid user token", code="not_staff")

        if user.status == StaffUser.StatusChoices.DEACTIVATED:
            raise AuthenticationFailed(
                "Your account has been deactivated. Contact your administrator.",
                code="deactivated",
            )

        return user


class PaxJWTAuthentication(BaseAuthentication):
    """
    Authenticates PAX users via their pax_token JWT.

    PAX tokens are simple JWT access tokens with:
    - user_id: PaxSession.id (UUID)
    - token_type: "pax_access"
    - pnr: The passenger's PNR
    - flight: The flight number
    """

    keyword = "Bearer"

    def authenticate(self, request):
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith(f"{self.keyword} "):
            return None

        token_str = auth_header.split(" ")[1]

        try:
            # Validate using simplejwt's AccessToken
            token = AccessToken(token_str)
        except Exception:
            raise AuthenticationFailed("Invalid or expired PAX token", code="token_invalid")

        # Verify this is a PAX token
        if token.get("token_type") != "pax_access":
            raise AuthenticationFailed("Not a valid PAX token", code="not_pax_token")

        # Fetch the PaxSession
        session_id = token.get("user_id")
        if not session_id:
            raise AuthenticationFailed("Invalid PAX token payload", code="invalid_payload")

        try:
            session = PaxSession.objects.get(id=session_id, status="ACTIVE")
        except PaxSession.DoesNotExist:
            raise AuthenticationFailed("PAX session not found or expired", code="session_expired")

        # Check expiry
        if session.is_expired:
            session.expire()
            raise AuthenticationFailed(
                "Your support session has closed. Please contact the airline directly.",
                code="session_expired",
            )

        return (session, token)

    def authenticate_header(self, request):
        return f'{self.keyword} realm="api"'


def get_pax_token(pax_session: PaxSession) -> str:
    """
    Generate a PAX JWT access token for a given PaxSession.

    The token includes PAX-specific claims and expires in 7 days.

    Returns:
        str: The encoded JWT token string
    """
    from rest_framework_simplejwt.tokens import AccessToken

    token = AccessToken()
    lifetime = settings.SIMPLE_JWT.get("REFRESH_TOKEN_LIFETIME", timedelta(days=7))
    token.set_exp(lifetime=lifetime)

    # Custom claims
    token["token_type"] = "pax_access"
    token["user_id"] = str(pax_session.id)
    token["pnr"] = pax_session.pnr
    token["flight"] = pax_session.flight
    token["role"] = "PAX"

    return str(token)


def get_staff_token_pair(staff_user: StaffUser) -> dict:
    """
    Generate access + refresh token pair for a staff user.

    Returns:
        dict: { 'access_token': str, 'refresh_token': str }
    """
    from rest_framework_simplejwt.tokens import RefreshToken

    refresh = RefreshToken.for_user(staff_user)
    return {
        "access_token": str(refresh.access_token),
        "refresh_token": str(refresh),
    }
