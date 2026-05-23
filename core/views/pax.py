"""
Phase 7 — PAX Session Management

Endpoints:
  POST /api/pax/sessions       — Create a PAX session (login/register with PNR)
  GET  /api/pax/sessions/{id}  — Get PAX session status
  POST /api/pax/login          — PAX login (PNR + name), returns JWT token

All endpoints provision a Mattermost user + private channel via the
auto-provisioning pipeline (provision_pax_session).
"""

import logging
from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.permissions import AllowAny
from rest_framework.exceptions import NotFound, ValidationError

from core.models import IrropsEvent, PaxSession
from core.mattermost import MattermostClient, MattermostError, provision_pax_session
from core.authentication import get_pax_token
from core.serializers import (
    PaxSessionCreateSerializer,
    PaxSessionResponseSerializer,
    PaxLoginSerializer,
    PaxSessionStatusResponseSerializer,
    PaxFlightResponseSerializer,
)

logger = logging.getLogger(__name__)


# ── 7.1 PAX SESSION CREATE ───────────────────────────────

class PaxSessionCreateView(APIView):
    """
    POST /api/pax/sessions

    Creates a new PAX session for a passenger.

    Flow:
      1. Accept PNR, first_name, last_name, phone_number (optional), event_id
      2. Validate the event is ACTIVE
      3. Check if an active session already exists for this PNR + event
         — if so, return the existing session with a fresh token
      4. Create PaxSession record
      5. Call provision_pax_session() to create MM user + channel + add ops
      6. Generate PAX JWT token
      7. Return session info + token + channel_id
    """

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = PaxSessionCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        data = serializer.validated_data
        pnr = data["pnr"]
        first_name = data["first_name"]
        last_name = data["last_name"]
        phone_number = data.get("phone_number")
        event_id = data["event_id"]

        # ── Step 1: Validate the event ──
        try:
            event = IrropsEvent.objects.get(
                id=event_id,
                status=IrropsEvent.StatusChoices.ACTIVE,
            )
        except IrropsEvent.DoesNotExist:
            raise NotFound(
                f"Active event '{event_id}' not found. "
                f"Please verify the event ID."
            )

        # ── Step 2: Check for existing active session (same PNR + event) ──
        existing = PaxSession.objects.filter(
            pnr=pnr,
            event=event,
            status=PaxSession.StatusChoices.ACTIVE,
        ).first()

        if existing:
            # Session already exists — refresh token and return
            logger.info(
                f"Existing PAX session found: {existing.id} (PNR={pnr}, event={event_id})"
            )

            # If already provisioned, return it directly
            if existing.mattermost_channel_id and existing.mattermost_user_id:
                token = get_pax_token(existing)

                response_data = PaxSessionResponseSerializer({
                    "session_id": existing.id,
                    "pnr": existing.pnr,
                    "first_name": existing.first_name,
                    "last_name": existing.last_name,
                    "flight": existing.flight,
                    "event_id": existing.event.id,
                    "mattermost_channel_id": existing.mattermost_channel_id,
                    "pax_token": token,
                    "expires_at": existing.expires_at,
                    "status": existing.status,
                }).data

                return Response(response_data, status=status.HTTP_200_OK)

            # Session exists but wasn't provisioned — provision now
            session = existing
        else:
            # ── Step 3: Create a new PaxSession ──
            # Determine flight from the event
            flight = event.flight_number

            # Default expiry: 7 days from now
            expires_at = timezone.now() + timedelta(
                days=int(
                    settings.SIMPLE_JWT.get("REFRESH_TOKEN_LIFETIME", timedelta(days=7)).days
                )
            )

            session = PaxSession.objects.create(
                pnr=pnr,
                first_name=first_name,
                last_name=last_name,
                phone_number=phone_number or "",
                flight=flight,
                event=event,
                source=data.get("source", PaxSession.SourceChoices.WEB),
                status=PaxSession.StatusChoices.ACTIVE,
                expires_at=expires_at,
            )
            logger.info(
                f"Created new PAX session: {session.id} (PNR={pnr}, event={event_id})"
            )

        # ── Step 4: Provision Mattermost user + channel ──
        try:
            mm_user_id, mm_channel_id = provision_pax_session(session)
        except MattermostError as e:
            logger.error(
                f"Failed to provision Mattermost for PAX session {session.id}: {e}"
            )
            # Session was created but provisioning failed — mark as expired
            session.expire()
            return Response(
                {
                    "error": (
                        "Failed to provision communication channels. "
                        "Please try again or contact support."
                    ),
                    "detail": str(e),
                },
                status=status.HTTP_502_BAD_GATEWAY,
            )

        # ── Step 5: Generate PAX JWT token ──
        token = get_pax_token(session)

        # ── Step 6: Return response ──
        response_data = PaxSessionResponseSerializer({
            "session_id": session.id,
            "pnr": session.pnr,
            "first_name": session.first_name,
            "last_name": session.last_name,
            "flight": session.flight,
            "event_id": session.event.id,
            "mattermost_channel_id": mm_channel_id,
            "pax_token": token,
            "expires_at": session.expires_at,
            "status": session.status,
        }).data

        return Response(response_data, status=status.HTTP_201_CREATED)


# ── 7.2 PAX LOGIN (PNR-based) ────────────────────────────

class PaxLoginView(APIView):
    """
    POST /api/pax/login

    Lightweight login for PAX users — accepts PNR + passenger name.
    Creates a session if none exists, or returns existing active session.

    This is the primary entry point for the PAX web app / WhatsApp flow.

    Flow:
      1. Validate PNR + first_name + last_name
      2. Look up or create session
      3. Return pax_token + session info
    """

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = PaxLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        data = serializer.validated_data
        pnr = data["pnr"]
        first_name = data["first_name"]
        last_name = data["last_name"]
        event_id = data.get("event_id")

        # ── Step 1: Find active event ──
        if event_id:
            try:
                event = IrropsEvent.objects.get(
                    id=event_id,
                    status=IrropsEvent.StatusChoices.ACTIVE,
                )
            except IrropsEvent.DoesNotExist:
                raise NotFound(f"Active event '{event_id}' not found.")
        else:
            # No event specified — find the most recent active event
            event = IrropsEvent.objects.filter(
                status=IrropsEvent.StatusChoices.ACTIVE
            ).order_by("-created_at").first()

            if not event:
                raise NotFound(
                    "No active events found. Please check back later."
                )
            event_id = event.id

        # ── Step 2: Find or create session ──
        existing = PaxSession.objects.filter(
            pnr=pnr,
            event=event,
            status=PaxSession.StatusChoices.ACTIVE,
        ).first()

        if existing:
            session = existing
            created = False

            # Update name if provided (passenger might correct spelling)
            fields_to_update = []
            if first_name and first_name != session.first_name:
                session.first_name = first_name
                fields_to_update.append("first_name")
            if last_name and last_name != session.last_name:
                session.last_name = last_name
                fields_to_update.append("last_name")
            if fields_to_update:
                session.save(update_fields=fields_to_update)

            logger.info(
                f"PAX login: existing session {session.id} for PNR {pnr}"
            )
        else:
            # Create new session
            expires_at = timezone.now() + timedelta(
                days=int(
                    settings.SIMPLE_JWT.get("REFRESH_TOKEN_LIFETIME", timedelta(days=7)).days
                )
            )

            session = PaxSession.objects.create(
                pnr=pnr,
                first_name=first_name,
                last_name=last_name,
                flight=event.flight_number,
                event=event,
                source=data.get("source", PaxSession.SourceChoices.WEB),
                status=PaxSession.StatusChoices.ACTIVE,
                expires_at=expires_at,
            )
            created = True
            logger.info(
                f"PAX login: created new session {session.id} for PNR {pnr}"
            )

        # ── Step 3: Provision Mattermost (if not already provisioned) ──
        if not session.mattermost_channel_id or not session.mattermost_user_id:
            try:
                mm_user_id, mm_channel_id = provision_pax_session(session)
            except MattermostError as e:
                logger.error(
                    f"PAX login: failed to provision MM for session {session.id}: {e}"
                )
                return Response(
                    {"error": "Failed to set up communication channel. Please try again."},
                    status=status.HTTP_502_BAD_GATEWAY,
                )
        else:
            mm_channel_id = session.mattermost_channel_id

        # ── Step 4: Generate JWT token ──
        token = get_pax_token(session)

        # ── Step 5: Get Mattermost user token for WebSocket ──
        mm_token = None
        if session.mattermost_user_id:
            try:
                mm_token = MattermostClient.get_user_token(session.mattermost_user_id)
            except (MattermostError, Exception) as e:
                logger.warning(
                    f"Failed to get Mattermost token for PAX session {session.id}: {e}"
                )

        response_data = PaxSessionResponseSerializer({
            "session_id": session.id,
            "pnr": session.pnr,
            "first_name": session.first_name,
            "last_name": session.last_name,
            "flight": session.flight,
            "event_id": session.event.id,
            "mattermost_channel_id": mm_channel_id,
            "pax_token": token,
            "expires_at": session.expires_at,
            "status": session.status,
        }).data

        if mm_token:
            response_data["mm_token"] = mm_token

        return Response(
            response_data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


# ── 7.3 PAX SESSION STATUS ───────────────────────────────

class PaxSessionStatusView(APIView):
    """
    GET /api/pax/sessions/{id}

    Returns the current status of a PAX session.

    Useful for checking expiry, and for the frontend to know
    if the session is still active or needs re-authentication.
    """

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, session_id):
        try:
            session = PaxSession.objects.select_related("event").get(id=session_id)
        except PaxSession.DoesNotExist:
            raise NotFound("PAX session not found.")

        # Auto-expire if overdue
        if session.status == PaxSession.StatusChoices.ACTIVE and session.is_expired:
            session.expire()

            # Also deactivate Mattermost user
            if session.mattermost_user_id:
                try:
                    MattermostClient.deactivate_user(session.mattermost_user_id)
                except MattermostError as e:
                    logger.warning(
                        f"Failed to deactivate MM user for expired session {session.id}: {e}"
                    )

        response_data = PaxSessionStatusResponseSerializer({
            "session_id": session.id,
            "pnr": session.pnr,
            "first_name": session.first_name,
            "last_name": session.last_name,
            "flight": session.flight,
            "event_id": session.event.id,
            "event_status": session.event.status,
            "mattermost_channel_id": session.mattermost_channel_id,
            "status": session.status,
            "is_expired": session.is_expired if session.status == "ACTIVE" else True,
            "expires_at": session.expires_at,
            "created_at": session.created_at,
        }).data

        return Response(response_data)


# ── 7.4 MANUAL SESSION EXPIRY ────────────────────────────

class PaxSessionExpireView(APIView):
    """
    POST /api/pax/sessions/{id}/expire

    Manually expire a PAX session (e.g., when a passenger checks out
    or an admin ends the session early).
    """

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request, session_id):
        try:
            session = PaxSession.objects.get(id=session_id)
        except PaxSession.DoesNotExist:
            raise NotFound("PAX session not found.")

        if session.status != PaxSession.StatusChoices.ACTIVE:
            raise ValidationError("Session is already expired.")

        session.expire()

        # Deactivate Mattermost user
        if session.mattermost_user_id:
            try:
                MattermostClient.deactivate_user(session.mattermost_user_id)
            except MattermostError as e:
                logger.warning(
                    f"Failed to deactivate MM user for expired session {session.id}: {e}"
                )

        logger.info(f"PAX session manually expired: {session.id}")

        return Response({
            "message": "PAX session expired successfully.",
            "session_id": session.id,
            "status": session.status,
        })


# ── 7.5 PAX FLIGHT STATUS ───────────────────────────────

class PaxFlightView(APIView):
    """
    GET /api/pax/flight?session_id=<id>

    Returns flight status and current arrangements for a PAX session.
    Useful for showing passengers their flight details and what's
    being arranged (hotel, transport, etc.) via the PAX portal.

    Query params:
      - session_id: The PAX session UUID (required)

    Response (200):
    {
        "session_id": "...",
        "pnr": "QKL7RM",
        "flight": "QR714",
        "origin": "DXB",
        "destination": "LHR",
        "airline": "Qatar Airways",
        "cancellation_reason": "Severe weather at LHR",
        "event_status": "ACTIVE",
        "vip": false
    }
    """

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        session_id = request.query_params.get("session_id", "")

        if not session_id:
            return Response(
                {"error": "session_id query parameter is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            session = PaxSession.objects.select_related("event").get(id=session_id)
        except PaxSession.DoesNotExist:
            raise NotFound("PAX session not found.")

        event = session.event

        response_data = PaxFlightResponseSerializer({
            "session_id": session.id,
            "pnr": session.pnr,
            "first_name": session.first_name,
            "last_name": session.last_name,
            "flight": session.flight,
            "origin": event.origin,
            "destination": event.destination,
            "airline": event.airline,
            "cancellation_reason": event.cancellation_reason,
            "event_status": event.status,
            "session_status": session.status,
            "vip": False,  # VIP status could come from a booking API later
            "created_at": session.created_at,
        }).data

        return Response(response_data)
