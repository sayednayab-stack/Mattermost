"""
Phase 5 — Channel Management APIs (Channel side)

Endpoints:
  GET /api/channels               — List channels for current user
  GET /api/channels/{id}/members  — Get channel members
"""

import logging

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.exceptions import NotFound, PermissionDenied

from core.models import ChannelMap, IrropsEvent, StaffUser, PaxSession
from core.mattermost import MattermostClient, MattermostError
from core.permissions import get_allowed_channel_types, role_has_channel_access

logger = logging.getLogger(__name__)


# ── LIST CHANNELS FOR CURRENT USER ───────────────────────

class UserChannelListView(APIView):
    """
    GET /api/channels?event_id=IRROPS-2025-05-28-QR714

    Returns channels the authenticated user has access to,
    optionally filtered by event.
    """

    def get(self, request):
        user = request.user
        event_id = request.query_params.get("event_id")

        # ── Step 1: Determine which channel types this user can see ──
        if isinstance(user, StaffUser):
            allowed_types = get_allowed_channel_types(user.role)
        elif isinstance(user, PaxSession):
            # PAX users can only see their own channel (returned separately)
            return self._get_pax_response(user)
        else:
            # Fallback for dev auto-auth (StaffUser always)
            allowed_types = get_allowed_channel_types(user.role)

        # ── Step 2: Build query ──
        channels_qs = ChannelMap.objects.filter(channel_type__in=allowed_types)

        if event_id:
            channels_qs = channels_qs.filter(event_id=event_id)
        else:
            # Default: only show active events
            active_event_ids = IrropsEvent.objects.filter(
                status=IrropsEvent.StatusChoices.ACTIVE
            ).values_list("id", flat=True)
            channels_qs = channels_qs.filter(event_id__in=active_event_ids)

        channels_qs = channels_qs.select_related("event").order_by(
            "event__created_at", "channel_type"
        )

        # ── Step 3: Build response ──
        result = []
        for ch in channels_qs:
            result.append({
                "id": ch.mattermost_channel_id,
                "type": ch.channel_type,
                "name": (
                    f"{ch.channel_type.replace('_', ' ').lower()} · "
                    f"{ch.event.flight_number} {ch.event.origin}→{ch.event.destination}"
                ),
                "event_id": ch.event.id,
                "event_status": ch.event.status,
                "flight_number": ch.event.flight_number,
                "unread_count": 0,  # Mattermost tracks this; stub for now
            })

        return Response({"channels": result})

    def _get_pax_response(self, pax_session: PaxSession) -> Response:
        """Return the single PAX channel for a PAX user."""
        channel = ChannelMap.objects.filter(
            mattermost_channel_id=pax_session.mattermost_channel_id
        ).select_related("event").first()

        if not channel:
            return Response({"channels": []})

        return Response({
            "channels": [{
                "id": channel.mattermost_channel_id,
                "type": "PAX",
                "name": (
                    f"PAX · {pax_session.pnr} · "
                    f"{pax_session.first_name} {pax_session.last_name}"
                ),
                "event_id": channel.event.id,
                "event_status": channel.event.status,
                "flight_number": channel.event.flight_number,
                "unread_count": 0,
            }]
        })


# ── GET CHANNEL MEMBERS ──────────────────────────────────

class ChannelMembersView(APIView):
    """
    GET /api/channels/{id}/members

    Returns the members of a given Mattermost channel.
    Only users with access to that channel type can view members.
    """

    def get(self, request, channel_id):
        user = request.user

        # ── Step 1: Look up channel mapping ──
        try:
            channel_map = ChannelMap.objects.get(
                mattermost_channel_id=channel_id
            )
        except ChannelMap.DoesNotExist:
            raise NotFound("Channel not found.")

        # ── Step 2: Check user has access to this channel type ──
        if isinstance(user, StaffUser):
            if not role_has_channel_access(user.role, channel_map.channel_type):
                raise PermissionDenied(
                    f"Your role ({user.role}) does not have access to "
                    f"'{channel_map.channel_type}' channels."
                )
        elif isinstance(user, PaxSession):
            if user.mattermost_channel_id != channel_id:
                raise PermissionDenied(
                    "You can only view members of your own PAX channel."
                )

        # ── Step 3: Fetch members from Mattermost ──
        try:
            members = MattermostClient.get_channel_members(channel_id)
        except MattermostError as e:
            logger.error(f"Failed to fetch channel members: {e}")
            members = []

        # ── Step 4: Enrich with local user data ──
        enriched_members = []
        for member in members:
            mm_user_id = member.get("user_id", "")
            staff = StaffUser.objects.filter(
                mattermost_id=mm_user_id
            ).first()
            pax = PaxSession.objects.filter(
                mattermost_user_id=mm_user_id
            ).first()

            if staff:
                enriched_members.append({
                    "user_id": mm_user_id,
                    "name": staff.full_name,
                    "role": staff.role,
                    "company": staff.company,
                    "type": "staff",
                })
            elif pax:
                enriched_members.append({
                    "user_id": mm_user_id,
                    "name": f"{pax.first_name} {pax.last_name}",
                    "role": "PAX",
                    "company": None,
                    "type": "pax",
                })
            else:
                enriched_members.append({
                    "user_id": mm_user_id,
                    "name": "Unknown",
                    "role": None,
                    "company": None,
                    "type": "unknown",
                })

        return Response({"members": enriched_members})
