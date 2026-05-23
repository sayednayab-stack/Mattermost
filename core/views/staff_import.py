"""
Phase 2 — CSV Bulk Import Endpoint

Provides:
- StaffImportView:  POST /api/admin/staff/import  — CSV bulk import of staff users

Only accessible to REZOLV_OPS users with can_manage_staff permission.
"""

import csv
import secrets
import io
import logging
from datetime import timedelta

from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.parsers import MultiPartParser, FormParser

from core.authentication import StaffJWTAuthentication
from core.models import StaffUser, PasswordResetToken
from core.permissions import IsAccountActive, HasRole, HasPermission
from core.tasks import send_welcome_email
from core.mattermost import MattermostClient, MattermostError

logger = logging.getLogger(__name__)


class StaffImportView(APIView):
    """
    POST /api/admin/staff/import

    Bulk import staff users from a CSV file.
    Only REZOLV_OPS with can_manage_staff permission can use this.

    CSV format:
        email, first_name, last_name, role, company
        sarah.chen@qatar.com, Sarah, Chen, AIRLINE_OCC, Qatar Airways
        david.okafor@novotel.com, David, Okafor, HOTEL, Novotel Dubai

    Flow:
        1. Parse the CSV file
        2. Validate each row
        3. Create accounts with status PENDING
        4. Provision Mattermost accounts
        5. Send welcome emails with set-password links
        6. Skip duplicates
        7. Return summary of created/skipped/failed

    Response (200):
    {
        "created": 47,
        "skipped": 2,
        "failed": 1,
        "errors": [
            { "row": 12, "reason": "invalid email format" }
        ]
    }
    """

    authentication_classes = [StaffJWTAuthentication]
    permission_classes = [IsAccountActive, HasRole, HasPermission]
    has_role_allowed_roles = ["REZOLV_OPS"]
    has_permission_required = "can_manage_staff"
    parser_classes = [MultiPartParser, FormParser]

    VALID_ROLES = [c.value for c in StaffUser.RoleChoices]

    def post(self, request):
        file = request.FILES.get("file")
        if not file:
            return Response(
                {"error": "CSV file is required. Upload as 'file' field."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # ── Parse CSV ──
        try:
            decoded = file.read().decode("utf-8-sig")
            reader = csv.DictReader(io.StringIO(decoded))
        except Exception as e:
            return Response(
                {"error": f"Failed to parse CSV: {str(e)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Validate headers
        required_headers = {"email", "first_name", "last_name", "role", "company"}
        provided_headers = set(reader.fieldnames or [])
        missing = required_headers - provided_headers
        if missing:
            return Response(
                {
                    "error": "CSV is missing required columns.",
                    "required_columns": list(required_headers),
                    "missing_columns": list(missing),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # ── Process rows ──
        created = 0
        skipped = 0
        failed = 0
        errors = []
        row_num = 0

        for row in reader:
            row_num += 1
            try:
                self._process_row(row, request.user, row_num, errors)
                created += 1
            except _SkipRow as e:
                skipped += 1
                errors.append({"row": row_num, "reason": str(e)})
            except _FailRow as e:
                failed += 1
                errors.append({"row": row_num, "reason": str(e)})

        logger.info(
            f"CSV import completed: {created} created, {skipped} skipped, {failed} failed"
        )

        return Response({
            "created": created,
            "skipped": skipped,
            "failed": failed,
            "errors": errors,
        })

    def _process_row(self, row: dict, invited_by, row_num: int, errors: list):
        """Process a single CSV row. Raises _SkipRow or _FailRow on issues."""
        email = row.get("email", "").strip().lower()
        first_name = row.get("first_name", "").strip()
        last_name = row.get("last_name", "").strip()
        role = row.get("role", "").strip().upper()
        company = row.get("company", "").strip()

        # ── Validate email ──
        if not email or "@" not in email:
            raise _FailRow("Invalid email format")

        # ── Validate required fields ──
        if not first_name or not last_name:
            raise _FailRow("Missing first_name or last_name")

        # ── Validate role ──
        if role not in self.VALID_ROLES:
            raise _FailRow(
                f"Invalid role '{role}'. Must be one of: {', '.join(self.VALID_ROLES)}"
            )

        if not company:
            raise _FailRow("Missing company name")

        # ── Skip duplicates ──
        if StaffUser.objects.filter(email=email).exists():
            raise _SkipRow(f"User '{email}' already exists")

        # ── Create the staff user ──
        user = StaffUser(
            email=email,
            first_name=first_name,
            last_name=last_name,
            role=role,
            company=company,
            status=StaffUser.StatusChoices.PENDING,
            invited_by=invited_by if isinstance(invited_by, StaffUser) else None,
        )
        # Set a random unusable password (user will set via welcome email)
        user.set_unusable_password()
        user.save()

        # ── Generate password reset token and send welcome email ──
        token_str = secrets.token_urlsafe(48)
        expires_at = timezone.now() + timedelta(hours=48)

        PasswordResetToken.objects.create(
            user=user,
            token=token_str,
            expires_at=expires_at,
        )

        send_welcome_email.delay(
            staff_user_id=str(user.id),
            reset_token=token_str,
        )

        # ── Provision Mattermost account ──
        mm_provisioned = False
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
            logger.warning(f"Mattermost provisioning failed for {email}: {e}")

        logger.info(
            f"CSV imported user: {email} ({role}) "
            f"MM: {'yes' if mm_provisioned else 'no'} "
            f"Welcome email: yes"
        )


class _SkipRow(Exception):
    """Raised to skip a row without counting it as a failure (e.g. duplicate)."""


class _FailRow(Exception):
    """Raised when a row fails validation."""
