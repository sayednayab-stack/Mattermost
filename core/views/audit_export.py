"""
Phase 9 — Audit Log Export Endpoint

Provides:
- AuditLogExportView:  GET /api/audit-logs/export  — Export audit logs as CSV

Requires can_view_audit_log permission (REZOLV_OPS only).
"""

import csv
import logging

from django.http import HttpResponse

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from core.authentication import StaffJWTAuthentication
from core.models import AuditLog
from core.permissions import IsAccountActive, HasPermission, IsStaffUser
from core.serializers import AuditLogQuerySerializer

logger = logging.getLogger(__name__)


class AuditLogExportView(APIView):
    """
    GET /api/audit-logs/export?event_id=IRROPS-2025-05-28-QR714&format=csv

    Exports audit log entries as a CSV file.
    Same filtering options as the list endpoint.

    Query params (same as list endpoint):
      - event_id, role, channel_type, source, search, start_date, end_date

    Additional params:
      - format: Output format (currently only 'csv' supported, default: csv)

    Requires can_view_audit_log permission (REZOLV_OPS only).

    Response: Content-Disposition: attachment; filename="audit-log-export.csv"
    """

    authentication_classes = [StaffJWTAuthentication]
    permission_classes = [IsAccountActive, IsStaffUser, HasPermission]
    has_permission_required = "can_view_audit_log"

    def get(self, request):
        # ── Parse filter params ──
        query_serializer = AuditLogQuerySerializer(data=request.query_params)
        query_serializer.is_valid(raise_exception=True)
        params = query_serializer.validated_data

        # ── Build queryset ──
        queryset = AuditLog.objects.all()

        if params.get("event_id"):
            queryset = queryset.filter(event_id=params["event_id"])
        if params.get("role"):
            queryset = queryset.filter(role=params["role"])
        if params.get("channel_type"):
            queryset = queryset.filter(channel_type=params["channel_type"])
        if params.get("source"):
            queryset = queryset.filter(source=params["source"])
        if params.get("search"):
            queryset = queryset.filter(message_text__icontains=params["search"])
        if params.get("start_date"):
            queryset = queryset.filter(timestamp__gte=params["start_date"])
        if params.get("end_date"):
            queryset = queryset.filter(timestamp__lte=params["end_date"])

        # Order by timestamp
        queryset = queryset.order_by("-timestamp")

        # ── Generate CSV ──
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = (
            'attachment; filename="audit-log-export.csv"'
        )

        writer = csv.writer(response)
        writer.writerow([
            "Timestamp",
            "Event ID",
            "Role",
            "Company",
            "Channel Type",
            "Channel Name",
            "Message",
            "Source",
            "Delivered",
            "Post ID",
        ])

        # Use streaming-friendly pagination — write 500 at a time
        batch_size = 500
        offset = 0
        while True:
            batch = queryset[offset : offset + batch_size]
            if not batch:
                break

            for log in batch:
                writer.writerow([
                    log.timestamp.isoformat() if log.timestamp else "",
                    log.event_id or "",
                    log.role or "",
                    log.company or "",
                    log.channel_type or "",
                    log.channel_name or "",
                    log.message_text,
                    log.source,
                    "Yes" if log.delivered else "No",
                    log.mattermost_post_id or "",
                ])

            offset += batch_size

        logger.info(
            f"Audit log CSV export: {offset} rows exported, "
            f"filters: event_id={params.get('event_id', 'none')}"
        )

        return response
