"""
DevAutoAuthMiddleware — automatic admin authentication for development.

When DEBUG=True and no valid JWT is provided, this middleware
auto-authenticates requests as the dev admin superuser (REZOLV_OPS),
allowing frontend testing without implementing Phase 2 auth first.

When DEBUG=False, this middleware does nothing.
"""

import logging

from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils.deprecation import MiddlewareMixin

logger = logging.getLogger(__name__)

StaffUser = get_user_model()


class DevAutoAuthMiddleware(MiddlewareMixin):
    """
    Middleware that auto-authenticates as the dev admin when DEBUG=True.

    If a request arrives without a valid JWT (request.user is AnonymousUser),
    and DEBUG is True, we look up or create the dev admin user and set them
    as the authenticated user for this request.

    This allows the frontend test UI to call all APIs without auth headers
    during development.
    """

    DEV_ADMIN_EMAIL = "admin@rezolv.dev"
    DEV_ADMIN_PASSWORD = "devadmin123"  # nosec — dev only

    def process_request(self, request):
        # Only apply in DEBUG mode
        if not settings.DEBUG:
            return None

        # Skip CSRF checks entirely in dev mode — the auto-auth bypass
        # means we trust all requests coming from the developer's machine
        setattr(request, '_dont_enforce_csrf_checks', True)
        request.csrf_processing_done = True

        # Don't override if already authenticated
        if request.user.is_authenticated:
            return None

        # Skip for admin URLs (Django admin has its own auth)
        if request.path.startswith("/admin/"):
            return None

        # Get or create the dev admin user
        user = self._get_dev_admin()

        # Set the user on the request (Django's authentication middleware
        # has already run, so we can safely set request.user)
        request.user = user

        # Also set for DRF's request._user (DRF caching)
        if hasattr(request, "_user"):
            request._user = user

        # Add a flag so views can detect dev mode if needed
        request.dev_auto_auth = True

        return None

    def _get_dev_admin(self):
        """Get or create the dev admin superuser."""
        user, created = StaffUser.objects.get_or_create(
            email=self.DEV_ADMIN_EMAIL,
            defaults={
                "first_name": "Dev",
                "last_name": "Admin",
                "role": StaffUser.RoleChoices.REZOLV_OPS,
                "company": "Rezolv",
                "status": StaffUser.StatusChoices.ACTIVE,
            },
        )

        if created:
            user.set_password(self.DEV_ADMIN_PASSWORD)
            user.save(update_fields=["password"])
            logger.info(
                f"Dev admin user created: {self.DEV_ADMIN_EMAIL} "
                f"(password: {self.DEV_ADMIN_PASSWORD})"
            )
        else:
            # Ensure the dev admin is always active and has REZOLV_OPS role
            changed = False
            if user.status != StaffUser.StatusChoices.ACTIVE:
                user.status = StaffUser.StatusChoices.ACTIVE
                changed = True
            if user.role != StaffUser.RoleChoices.REZOLV_OPS:
                user.role = StaffUser.RoleChoices.REZOLV_OPS
                changed = True
            if changed:
                user.save(update_fields=["status", "role"])

        return user
