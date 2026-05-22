"""
Phase 5 — Channel Management APIs (Event side)

Endpoints:
  POST /api/events/create    — Create IRROPS event + auto-create channels
  GET  /api/events           — List active events
  PUT  /api/events/{id}/resolve — Resolve an event
  PUT  /api/events/{id}/close   — Close an event
"""

import logging
from datetime import date

from django.conf import settings
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.exceptions import NotFound, ValidationError

from core.models import IrropsEvent, ChannelMap, StaffUser
from core.mattermost import MattermostClient, MattermostError
from core.permissions import get_allowed_channel_types

from core.serializers import (
    CreateEventSerializer,
    EventListQuerySerializer,
    EventResponseSerializer,
    EventDetailSerializer,
)

logger = logging.getLogger(__name__)


def _generate_event_id(flight_number: str) -> str:
    """Generate an IRROPS event ID like IRROPS-2025-05-28-QR714."""
    today = date.today().isoformat()
    code = flight_number.upper().replace(" ", "")
    return f"IRROPS-{today}-{code}"


def _generate_channel_name(
    channel_type: str,
    flight_number: str,
    event_date: date,
) -> str:
    """Generate a Mattermost channel name like ops-airline-qr714-20250528."""
    ch_type = channel_type.lower().replace("_", "-")
    flight = flight_number.lower().replace(" ", "")
    date_str = event_date.strftime("%Y%m%d")
    return f"{ch_type}-{flight}-{date_str}"


CHANNEL_TYPES_TO_CREATE = [
    ChannelMap.ChannelTypeChoices.OPS_AIRLINE,
    ChannelMap.ChannelTypeChoices.OPS_HOTEL,
    ChannelMap.ChannelTypeChoices.OPS_TRANSPORT,
    ChannelMap.ChannelTypeChoices.OPS_CREW,
    ChannelMap.ChannelTypeChoices.BROADCAST,
]


# ── CREATE EVENT ─────────────────────────────────────────

class EventCreateView(APIView):
    """
    POST /api/events/create

    Creates an IRROPS event and auto-creates 5 Mattermost channels
    (ops-airline, ops-hotel, ops-transport, ops-crew, broadcast).

    Automatically adds all active REZOLV_OPS agents to all channels.
    """

    def post(self, request):
        serializer = CreateEventSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        data = serializer.validated_data
        event_id = _generate_event_id(data["flight_number"])

        # ── Step 1: Check for duplicate ──
        if IrropsEvent.objects.filter(id=event_id).exists():
            return Response(
                {"error": f"Event '{event_id}' already exists."},
                status=status.HTTP_409_CONFLICT,
            )

        # ── Step 2: Create the event record ──
        event = IrropsEvent.objects.create(
            id=event_id,
            flight_number=data["flight_number"],
            origin=data["origin"],
            destination=data["destination"],
            airline=data["airline"],
            cancellation_reason=data["cancellation_reason"],
            pax_count=data["pax_count"],
            vip_count=data["vip_count"],
        )

        # ── Step 3: Auto-create Mattermost channels ──
        channels_created = {}
        channel_errors = []

        for ch_type in CHANNEL_TYPES_TO_CREATE:
            channel_name = _generate_channel_name(
                ch_type, data["flight_number"], date.today()
            )
            display_name = (
                f"{ch_type.replace('_', ' ').title()} · "
                f"{data['flight_number']} {data['origin']}→{data['destination']}"
            )

            try:
                mm_channel_id = MattermostClient.create_channel(
                    team_id=MattermostClient.TEAM_ID,
                    name=channel_name,
                    display_name=display_name,
                    private=True,
                )

                ChannelMap.objects.create(
                    event=event,
                    channel_type=ch_type,
                    mattermost_channel_id=mm_channel_id,
                    channel_name=channel_name,
                )

                channels_created[ch_type.lower()] = mm_channel_id

            except MattermostError as e:
                logger.error(f"Failed to create MM channel {channel_name}: {e}")
                channel_errors.append({ch_type: str(e)})

        # ── Step 4: Add all active REZOLV_OPS to all channels ──
        ops_agents = StaffUser.objects.filter(
            role=StaffUser.RoleChoices.REZOLV_OPS,
            status=StaffUser.StatusChoices.ACTIVE,
        )
        for ch_map in ChannelMap.objects.filter(event=event):
            for ops in ops_agents:
                if ops.mattermost_id:
                    try:
                        MattermostClient.add_to_channel(
                            ops.mattermost_id,
                            ch_map.mattermost_channel_id,
                        )
                    except MattermostError as e:
                        logger.warning(
                            f"Failed to add ops {ops.email} to channel "
                            f"{ch_map.mattermost_channel_id}: {e}"
                        )

        logger.info(
            f"Event created: {event_id}, "
            f"channels: {len(channels_created)}, "
            f"ops_agents_notified: {ops_agents.count()}"
        )

        response_data = EventResponseSerializer({
            "event_id": event.id,
            "channels": channels_created,
            "channel_errors": channel_errors if channel_errors else None,
        }).data

        return Response(response_data, status=status.HTTP_201_CREATED)


# ── LIST EVENTS ──────────────────────────────────────────

class EventListView(APIView):
    """
    GET /api/events?status=ACTIVE&page=0&per_page=20

    Lists IRROPS events, filterable by status.
    """

    def get(self, request):
        query_serializer = EventListQuerySerializer(data=request.query_params)
        query_serializer.is_valid(raise_exception=True)

        params = query_serializer.validated_data
        status_filter = params["status"]
        page = params["page"]
        per_page = params["per_page"]

        queryset = IrropsEvent.objects.all()
        if status_filter:
            queryset = queryset.filter(status=status_filter)

        # Simple pagination
        start = page * per_page
        end = start + per_page
        total = queryset.count()
        events = queryset.order_by("-created_at")[start:end]

        serializer = EventDetailSerializer(events, many=True)

        return Response({
            "total": total,
            "page": page,
            "per_page": per_page,
            "events": serializer.data,
        })


# ── RESOLVE EVENT ────────────────────────────────────────

class EventResolveView(APIView):
    """
    PUT /api/events/{id}/resolve

    Marks an event as RESOLVED.
    """

    def put(self, request, event_id):
        try:
            event = IrropsEvent.objects.get(id=event_id)
        except IrropsEvent.DoesNotExist:
            raise NotFound(f"Event '{event_id}' not found.")

        if event.status == IrropsEvent.StatusChoices.CLOSED:
            raise ValidationError("Cannot resolve a closed event.")

        event.resolve()

        logger.info(f"Event resolved: {event_id}")
        return Response({
            "message": f"Event '{event_id}' resolved successfully.",
            "status": event.status,
            "resolved_at": event.resolved_at,
        })


# ── CLOSE EVENT ──────────────────────────────────────────

class EventCloseView(APIView):
    """
    PUT /api/events/{id}/close

    Marks an event as CLOSED. Only possible after RESOLVED.
    """

    def put(self, request, event_id):
        try:
            event = IrropsEvent.objects.get(id=event_id)
        except IrropsEvent.DoesNotExist:
            raise NotFound(f"Event '{event_id}' not found.")

        if event.status == IrropsEvent.StatusChoices.ACTIVE:
            raise ValidationError(
                "Cannot close an active event. Resolve it first."
            )
        if event.status == IrropsEvent.StatusChoices.CLOSED:
            raise ValidationError("Event is already closed.")

        event.close()

        logger.info(f"Event closed: {event_id}")
        return Response({
            "message": f"Event '{event_id}' closed successfully.",
            "status": event.status,
            "closed_at": event.closed_at,
        })
