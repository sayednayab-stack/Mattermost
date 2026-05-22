"""
Phase 9 — Audit Log Query Endpoints

Provides query access to the AuditLog model for monitoring and compliance.

Endpoints:
  GET  /api/audit-logs          — List audit logs with filtering & pagination
  GET  /api/audit-logs/{id}     — Get a single audit log entry detail

All endpoints require authentication (staff JWT) and can_view_audit_log permission.
"""

import logging

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.exceptions import NotFound

from core.models import AuditLog, StaffUser
from core.permissions import IsAccountActive, HasPermission, IsStaffUser
from core.serializers import (
    AuditLogQuerySerializer,
    AuditLogItemSerializer,
    AuditLogDetailSerializer,
)
from core.authentication import StaffJWTAuthentication

logger = logging.getLogger(__name__)


class AuditLogListView(APIView):
    """
    GET /api/audit-logs

    Lists audit log entries with optional filtering and pagination.

    Query params:
      - event_id: Filter by IRROPS event ID
      - role: Filter by sender role (REZOLV_OPS, AIRLINE_OCC, HOTEL, TRANSPORT, CREW, PAX)
      - channel_type: Filter by channel type (OPS_AIRLINE, OPS_HOTEL, etc.)
      - source: Filter by source (APP, WEB, WHATSAPP)
      - start_date: Filter by timestamp >= this value (ISO 8601)
      - end_date: Filter by timestamp <= this value (ISO 8601)
      - search: Text search on message_text (case-insensitive contains)
      - page: Page number (0-indexed, default 0)
      - per_page: Items per page (default 50, max 200)

    Requires can_view_audit_log permission (REZOLV_OPS only).
    """

    authentication_classes = [StaffJWTAuthentication]
    permission_classes = [IsAccountActive, IsStaffUser, HasPermission]
    has_permission_required = "can_view_audit_log"

    def get(self, request):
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

        # ── Pagination ──
        page = params.get("page", 0)
        per_page = min(params.get("per_page", 50), 200)
        total = queryset.count()

        start = page * per_page
        end = start + per_page
        page_items = queryset[start:end]

        # ── Serialize ──
        item_serializer = AuditLogItemSerializer(page_items, many=True)

        return Response({
            "logs": item_serializer.data,
            "total": total,
            "page": page,
            "per_page": per_page,
            "has_more": end < total,
        })


class AuditLogDetailView(APIView):
    """
    GET /api/audit-logs/{id}

    Returns the full detail of a single audit log entry.

    Requires can_view_audit_log permission (REZOLV_OPS only).
    """

    authentication_classes = [StaffJWTAuthentication]
    permission_classes = [IsAccountActive, IsStaffUser, HasPermission]
    has_permission_required = "can_view_audit_log"

    def get(self, request, log_id):
        try:
            audit_log = AuditLog.objects.get(id=log_id)
        except AuditLog.DoesNotExist:
            raise NotFound("Audit log entry not found.")

        serializer = AuditLogDetailSerializer(audit_log)
        return Response(serializer.data)
