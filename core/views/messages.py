"""
Phase 6 — Message Flow APIs

Endpoints:
  POST   /api/messages/send
  GET    /api/messages/{channel_id}
  POST   /api/messages/broadcast
  POST   /api/messages/{id}/pin
  DELETE /api/messages/{id}

All endpoints validate JWT + RBAC on every request.
"""
import logging
from datetime import datetime, timezone

from django.conf import settings
from django.utils import timezone as django_timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.exceptions import APIException, ValidationError, PermissionDenied, NotFound

from core.models import (
    ChannelMap, IrropsEvent, StaffUser, PaxSession, AuditLog
)
from core.mattermost import MattermostClient, MattermostError
from core.permissions import (
    HasRole, HasPermission,
    IsAccountActive,
    role_has_channel_access, role_has_permission,
)
from core.serializers import (
    SendMessageSerializer,
    MessageHistoryQuerySerializer,
    BroadcastMessageSerializer,
)
from core.authentication import StaffJWTAuthentication, PaxJWTAuthentication

logger = logging.getLogger(__name__)


class EventNotActive(APIException):
    """Raised when attempting an action on a non-active IRROPS event."""
    status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
    default_detail = "Cannot perform this action on a non-active event."
    default_code = "event_not_active"


# ── HELPERS ──────────────────────────────────────────────

def _resolve_sender(mattermost_user_id: str) -> dict:
    """
    Resolve a Mattermost user ID to enriched sender info.

    Checks StaffUser first, then PaxSession.

    Returns:
        dict: { 'name': str, 'role': str|None, 'company': str|None }
    """
    # Check staff users
    staff = StaffUser.objects.filter(mattermost_id=mattermost_user_id).first()
    if staff:
        return {
            "name": staff.full_name,
            "role": staff.role,
            "company": staff.company,
        }

    # Check PAX sessions
    pax = PaxSession.objects.filter(mattermost_user_id=mattermost_user_id).first()
    if pax:
        return {
            "name": f"{pax.first_name} {pax.last_name}",
            "role": "PAX",
            "company": None,
        }

    # Unknown sender
    return {
        "name": "Unknown",
        "role": None,
        "company": None,
    }


def _enrich_posts(posts: list) -> list:
    """
    Enrich a list of Mattermost posts with sender information.

    Args:
        posts: List of post dicts from Mattermost API.

    Returns:
        list: Enriched message dicts with 'id', 'text', 'sender', 'timestamp'.
    """
    enriched = []
    for post in posts:
        # Skip system messages (e.g., join/leave)
        if post.get("type", "") != "":
            continue

        user_id = post.get("user_id", "")
        sender_info = _resolve_sender(user_id)

        # Parse timestamp (Mattermost uses milliseconds since epoch)
        create_at = post.get("create_at", 0)
        if create_at:
            timestamp = datetime.fromtimestamp(create_at / 1000, tz=timezone.utc)
        else:
            timestamp = django_timezone.now()

        enriched.append({
            "id": post.get("id", ""),
            "text": post.get("message", ""),
            "sender": sender_info,
            "timestamp": timestamp,
        })

    return enriched


def _write_audit_log(
    event: IrropsEvent,
    message_text: str,
    staff_user: StaffUser = None,
    pax_session: PaxSession = None,
    channel_map: ChannelMap = None,
    mattermost_post_id: str = None,
    source: str = "APP",
    delivered: bool = True,
):
    """Write an audit log entry for a message."""

    # Determine role/company from sender
    role = None
    company = None
    if staff_user:
        role = staff_user.role
        company = staff_user.company
    elif pax_session:
        role = "PAX"
        company = None

    AuditLog.objects.create(
        event=event,
        message_text=message_text,
        sent_by_staff=staff_user,
        sent_by_pax=pax_session,
        role=role,
        company=company,
        channel_type=channel_map.channel_type if channel_map else None,
        channel_name=channel_map.channel_name if channel_map else None,
        source=source,
        mattermost_post_id=mattermost_post_id,
        delivered=delivered,
        timestamp=django_timezone.now(),
    )


# ── 6.1 SEND MESSAGE ─────────────────────────────────────

class SendMessageView(APIView):
    """
    POST /api/messages/send

    Posts a message to a Mattermost channel on behalf of an authenticated user.

    Flow:
      1. Validate JWT token
      2. Look up ChannelMap by mattermost_channel_id
      3. Check role has access to this channel_type
      4. Check channel/event is active
      5. Post to Mattermost via Admin API
      6. Return post_id and timestamp
    """
    authentication_classes = [StaffJWTAuthentication, PaxJWTAuthentication]
    permission_classes = [IsAccountActive]

    def post(self, request):
        serializer = SendMessageSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        channel_id = serializer.validated_data["channel_id"]
        message_text = serializer.validated_data["message"]
        event_id = serializer.validated_data["event_id"]

        user = request.user
        is_staff = isinstance(user, StaffUser)
        is_pax = isinstance(user, PaxSession)

        # ── Step 1: Look up channel mapping ──
        try:
            channel_map = ChannelMap.objects.get(mattermost_channel_id=channel_id)
        except ChannelMap.DoesNotExist:
            raise NotFound("Channel not found. No matching IRROPS channel mapping exists.")

        # ── Step 2: Verify channel belongs to this event ──
        if channel_map.event_id != event_id:
            raise ValidationError(
                {"event_id": "This channel does not belong to the specified event."}
            )

        # ── Step 3: Check event is active ──
        event = channel_map.event
        if event.status != IrropsEvent.StatusChoices.ACTIVE:
            raise EventNotActive(
                f"Cannot post to a non-active event. The event is '{event.status}'."
            )

        # ── Step 4: Check role has access to this channel type ──
        if is_staff:
            if not role_has_channel_access(user.role, channel_map.channel_type):
                raise PermissionDenied(
                    f"Your role ({user.role}) does not have access to "
                    f"'{channel_map.channel_type}' channels."
                )
        elif is_pax:
            # PAX users can only post to their own PAX channel
            if channel_map.channel_type != "PAX":
                raise PermissionDenied(
                    "PAX users can only post to their own PAX channel."
                )
            # Also verify the channel belongs to this PAX session
            if user.mattermost_channel_id != channel_id:
                raise PermissionDenied(
                    "You can only post to your own PAX session channel."
                )

        # ── Step 5: Post to Mattermost (with local fallback) ──
        post_id = None
        mm_available = bool(
            settings.MATTERMOST_URL and settings.MATTERMOST_BOT_TOKEN
        )

        if mm_available:
            try:
                # Post as the user if they have a Mattermost ID, else as bot
                mm_user_id = None
                if is_staff and user.mattermost_id:
                    mm_user_id = user.mattermost_id
                elif is_pax and user.mattermost_user_id:
                    mm_user_id = user.mattermost_user_id

                props = {"from_rezolv": True}
                post_id = MattermostClient.post_message(
                    channel_id=channel_id,
                    message=message_text,
                    user_id=mm_user_id,
                    props=props,
                )
            except MattermostError as e:
                logger.error(f"Failed to post message to Mattermost: {e}")
                # Fall through — message is still stored in AuditLog

        # ── Step 6: Write audit log ──
        _write_audit_log(
            event=event,
            message_text=message_text,
            staff_user=user if is_staff else None,
            pax_session=user if is_pax else None,
            channel_map=channel_map,
            mattermost_post_id=post_id or f"local-{django_timezone.now().timestamp()}",
            source="APP",
            delivered=mm_available,
        )

        logger.info(
            f"Message sent: post_id={post_id or 'local'}, channel={channel_id}, "
            f"user={user.id}, event={event_id}"
        )

        return Response(
            {
                "post_id": post_id or "local",
                "timestamp": django_timezone.now(),
                "local": not mm_available,
            },
            status=status.HTTP_201_CREATED,
        )


# ── 6.2 & 6.5 MESSAGE DETAIL (GET history / DELETE) ─────

class MessageDetailView(APIView):
    """
    GET    /api/messages/{id}?page=0&per_page=60   — message history by channel_id
    DELETE /api/messages/{id}                       — delete a post by post_id

    Note: The spec uses the same URL pattern for both channel history and
    post deletion. Django dispatches by HTTP method, so GET retrieves
    history (interpreting {id} as channel_id) and DELETE removes a post
    (interpreting {id} as post_id). RBAC is enforced on each method.
    """
    authentication_classes = [StaffJWTAuthentication, PaxJWTAuthentication]
    permission_classes = [IsAccountActive]

    def get(self, request, identifier):
        """
        GET /api/messages/{channel_id}?page=0&per_page=60

        Retrieves message history from a Mattermost channel with enriched sender info.
        """
        query_serializer = MessageHistoryQuerySerializer(data=request.query_params)
        query_serializer.is_valid(raise_exception=True)

        page = query_serializer.validated_data["page"]
        per_page = query_serializer.validated_data["per_page"]

        user = request.user
        is_staff = isinstance(user, StaffUser)

        # ── Look up channel mapping ──
        try:
            channel_map = ChannelMap.objects.get(mattermost_channel_id=identifier)
        except ChannelMap.DoesNotExist:
            raise NotFound("Channel not found.")

        # ── Check role has access to this channel type ──
        if is_staff:
            if not role_has_channel_access(user.role, channel_map.channel_type):
                raise PermissionDenied(
                    f"Your role ({user.role}) does not have access to "
                    f"'{channel_map.channel_type}' channels."
                )
        else:
            # PAX users can only view their own channel
            pax = user
            if pax.mattermost_channel_id != identifier:
                raise PermissionDenied("You can only view your own PAX channel.")

        # ── Fetch posts from Mattermost (with local fallback) ──
        mm_available = bool(
            settings.MATTERMOST_URL and settings.MATTERMOST_BOT_TOKEN
        )

        if mm_available:
            try:
                posts = MattermostClient.get_channel_posts(
                    channel_id=identifier,
                    page=page,
                    per_page=per_page,
                )
                enriched = _enrich_posts(posts)
                return Response({"messages": enriched})
            except MattermostError as e:
                logger.error(f"Failed to fetch posts from Mattermost: {e}")
                # Fall through to local AuditLog fallback

        # ── Fallback: return messages from AuditLog ──
        audit_logs = AuditLog.objects.filter(
            channel_name=channel_map.channel_name,
            event=channel_map.event,
        ).order_by("-timestamp")[:per_page]

        local_messages = []
        for log in audit_logs:
            sender_name = "Unknown"
            sender_role = log.role
            sender_company = log.company
            if log.sent_by_staff:
                sender_name = log.sent_by_staff.full_name
            elif log.sent_by_pax:
                sender_name = f"{log.sent_by_pax.first_name} {log.sent_by_pax.last_name}"

            local_messages.append({
                "id": str(log.id),
                "text": log.message_text,
                "sender": {
                    "name": sender_name,
                    "role": sender_role,
                    "company": sender_company,
                },
                "timestamp": log.timestamp,
            })

        return Response({"messages": local_messages})

    def delete(self, request, identifier):
        """
        DELETE /api/messages/{post_id}

        Deletes a message from Mattermost.
        Only REZOLV_OPS can delete messages (requires can_delete_messages permission).
        """
        user = request.user

        # Only REZOLV_OPS with can_delete_messages permission can delete
        if not isinstance(user, StaffUser):
            raise PermissionDenied("Only staff users can delete messages.")
        if user.role != "REZOLV_OPS":
            raise PermissionDenied("Only REZOLV_OPS can delete messages.")
        if not role_has_permission(user.role, "can_delete_messages"):
            raise PermissionDenied("Your role does not have delete permission.")

        try:
            MattermostClient.delete_post(identifier)
            return Response(status=status.HTTP_204_NO_CONTENT)
        except MattermostError as e:
            logger.error(f"Failed to delete post {identifier}: {e}")
            return Response(
                {"error": "Failed to delete post."},
                status=status.HTTP_502_BAD_GATEWAY,
            )


# ── 6.3 SEND BROADCAST ───────────────────────────────────

class BroadcastMessageView(APIView):
    """
    POST /api/messages/broadcast

    Sends a broadcast message to an event's BROADCAST channel and optionally
    to WhatsApp for PAX delivery.

    Flow:
      1. Validate JWT (staff only, requires can_broadcast permission)
      2. Look up event and its BROADCAST channel
      3. Post broadcast message to Mattermost
      4. If WHATSAPP in channels, trigger async WhatsApp delivery
      5. Return delivery report
    """
    authentication_classes = [StaffJWTAuthentication]
    permission_classes = [IsAccountActive, HasRole, HasPermission]
    has_role_allowed_roles = ["REZOLV_OPS", "AIRLINE_OCC"]
    has_permission_required = "can_broadcast"

    def post(self, request):
        serializer = BroadcastMessageSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        event_id = serializer.validated_data["event_id"]
        message_text = serializer.validated_data["message"]
        audience = serializer.validated_data["audience"]
        delivery_channels = serializer.validated_data["channels"]

        user = request.user

        # ── Step 1: Look up event ──
        try:
            event = IrropsEvent.objects.get(id=event_id, status=IrropsEvent.StatusChoices.ACTIVE)
        except IrropsEvent.DoesNotExist:
            raise NotFound("Active event not found.")

        # ── Step 2: Post broadcast to Mattermost ──
        broadcast_channel = None
        broadcast_post_id = None

        try:
            # Post to the BROADCAST channel
            channel_map = ChannelMap.objects.get(
                event=event, channel_type="BROADCAST"
            )
            broadcast_channel = channel_map.mattermost_channel_id

            broadcast_post_id = MattermostClient.post_message(
                channel_id=broadcast_channel,
                message=f"📢 **BROADCAST** — {message_text}",
                user_id=user.mattermost_id if user.mattermost_id else None,
                props={
                    "from_rezolv": True,
                    "broadcast": True,
                    "audience": audience,
                },
            )
        except ChannelMap.DoesNotExist:
            logger.warning(f"No BROADCAST channel found for event {event_id}")
        except MattermostError as e:
            logger.error(f"Failed to post broadcast to Mattermost: {e}")

        # ── Step 4: Write audit log ──
        _write_audit_log(
            event=event,
            message_text=message_text,
            staff_user=user,
            channel_map=ChannelMap(
                event=event,
                channel_type="BROADCAST",
                channel_name=f"broadcast-{event.flight_number.lower()}",
                mattermost_channel_id=broadcast_channel or "",
            ),
            mattermost_post_id=broadcast_post_id,
            source="APP",
            delivered=True,
        )

        # ── Step 5: Handle WhatsApp delivery ──
        pax_count = 0
        wa_delivered = 0
        wa_pending = 0

        if "WHATSAPP" in delivery_channels:
            # Count PAX sessions for this event
            pax_sessions = PaxSession.objects.filter(
                event=event,
                status=PaxSession.StatusChoices.ACTIVE,
            )

            # Filter by audience if specified
            if "PAX" in audience or "ALL" in audience:
                target_pax = pax_sessions
            else:
                target_pax = pax_sessions.none()

            pax_count = target_pax.count()

            # Trigger async WhatsApp delivery for each PAX with a linked phone
            if pax_count > 0:
                from core.tasks import send_broadcast_whatsapp

                for pax in target_pax:
                    whatsapp_sessions = pax.whatsapp_sessions.filter(window_open=True)
                    for wa_session in whatsapp_sessions:
                        send_broadcast_whatsapp.delay(
                            phone_number=wa_session.phone_number,
                            message=message_text,
                            event_id=event_id,
                        )
                        wa_pending += 1

                wa_delivered = 0  # Will be updated by Celery callbacks
                logger.info(
                    f"Queued {wa_pending} WhatsApp messages for broadcast "
                    f"on event {event_id}"
                )

        logger.info(
            f"Broadcast sent: event={event_id}, audience={audience}, "
            f"channels={delivery_channels}, by={user.email}"
        )

        return Response({
            "broadcast_id": broadcast_post_id or f"bc-{event_id}",
            "delivered_app": 1 if broadcast_post_id else 0,
            "delivered_wa": wa_delivered,
            "pending_wa": wa_pending,
        })


# ── 6.4 PIN MESSAGE ──────────────────────────────────────

class PinMessageView(APIView):
    """
    POST /api/messages/{id}/pin

    Pins a message in its channel.
    Only REZOLV_OPS can pin messages.
    """
    authentication_classes = [StaffJWTAuthentication]
    permission_classes = [IsAccountActive, HasRole]
    has_role_allowed_roles = ["REZOLV_OPS"]

    def post(self, request, post_id):
        try:
            MattermostClient.pin_post(post_id)
            return Response({"message": "Post pinned successfully."})
        except MattermostError as e:
            logger.error(f"Failed to pin post {post_id}: {e}")
            return Response(
                {"error": "Failed to pin post."},
                status=status.HTTP_502_BAD_GATEWAY,
            )
