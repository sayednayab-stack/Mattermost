"""
Phase 9 — Mattermost Outgoing Webhook Receiver

Mattermost outgoing webhooks fire HTTP POST requests to a configured URL when
a user posts a message matching a trigger word (or any message if no trigger is set).

This endpoint receives those webhooks, resolves the sender and channel, and
writes an AuditLog entry to keep Rezolv's message log in sync with Mattermost.

Mattermost outgoing webhook payload format (POST):
  {
    "token": "shared-secret-token",        // For webhook verification
    "team_id": "team-id",
    "team_domain": "rezolv",
    "channel_id": "channel-id",            // Mattermost channel ID
    "channel_name": "ops-airline-qr714",
    "timestamp": 1717000000000,            // Milliseconds since epoch
    "user_id": "user-id",
    "user_name": "john.doe",
    "post_id": "post-id",
    "text": "Hello from Mattermost!",      // Message text
    "trigger_word": "trigger",
    "file_ids": "comma,separated,file,ids"
  }

The endpoint authenticates the webhook by comparing the token field against
MATTERMOST_WEBHOOK_SECRET in settings.
"""

import logging
from datetime import datetime, timezone

from django.conf import settings
from django.utils import timezone as django_timezone
from django.views.decorators.csrf import csrf_exempt
from django.http import JsonResponse, HttpResponse
from django.views import View

from core.models import ChannelMap, StaffUser, PaxSession, AuditLog, IrropsEvent
from core.mattermost import MattermostClient, MattermostError

logger = logging.getLogger(__name__)


@csrf_exempt
def mattermost_webhook(request):
    """
    POST /api/webhooks/mattermost

    Receives outgoing webhook payloads from Mattermost and syncs the message
    into Rezolv's AuditLog.

    This is a function-based view decorated with @csrf_exempt because:
    - Mattermost sends raw POST data without a CSRF token
    - The shared webhook token provides authentication, not Django's session auth

    Flow:
      1. Verify the webhook token matches MATTERMOST_WEBHOOK_SECRET
      2. Look up the ChannelMap by Mattermost channel_id
      3. Resolve the sender (StaffUser or PaxSession) by Mattermost user_id
      4. Create an AuditLog entry for the synced message
      5. Return a 200 OK response to acknowledge receipt
    """
    if request.method != "POST":
        return JsonResponse(
            {"error": "Only POST requests are accepted."},
            status=405,
        )

    # ── Step 1: Verify webhook token ──
    webhook_secret = settings.MATTERMOST_WEBHOOK_SECRET
    if not webhook_secret:
        logger.warning("MATTERMOST_WEBHOOK_SECRET not configured. Skipping webhook verification.")

    payload_token = request.POST.get("token", "")
    if webhook_secret and payload_token != webhook_secret:
        logger.warning(
            f"Mattermost webhook token mismatch. "
            f"Expected: {webhook_secret[:4]}..., Got: {payload_token[:4]}..."
        )
        return JsonResponse(
            {"error": "Invalid webhook token."},
            status=403,
        )

    # ── Step 2: Extract payload ──
    # Mattermost sends outgoing webhooks as form-encoded POST data
    channel_id = request.POST.get("channel_id", "")
    user_id = request.POST.get("user_id", "")
    message_text = request.POST.get("text", "")
    post_id = request.POST.get("post_id", "")
    channel_name = request.POST.get("channel_name", "")
    timestamp_ms = request.POST.get("timestamp", "")

    logger.info(
        f"Mattermost webhook received: channel={channel_name}({channel_id}), "
        f"user={user_id}, post={post_id[:8]}..."
    )

    if not channel_id or not post_id:
        logger.warning("Incomplete webhook payload: missing channel_id or post_id")
        return JsonResponse(
            {"error": "Incomplete payload."},
            status=400,
        )

    # ── Step 3: Look up ChannelMap ──
    try:
        channel_map = ChannelMap.objects.get(mattermost_channel_id=channel_id)
        event = channel_map.event
        channel_type = channel_map.channel_type
    except ChannelMap.DoesNotExist:
        logger.info(f"No ChannelMap for Mattermost channel {channel_id} — creating lightweight audit entry")
        # Try to find the event from channel name pattern
        event = None
        channel_type = None

    # ── Step 4: Resolve sender ──
    staff_user = StaffUser.objects.filter(mattermost_id=user_id).first()
    pax_session = PaxSession.objects.filter(mattermost_user_id=user_id).first()

    role = None
    company = None
    if staff_user:
        role = staff_user.role
        company = staff_user.company
    elif pax_session:
        role = "PAX"
        company = None
    else:
        logger.info(f"Unknown Mattermost user {user_id} — logging as 'unknown'")

    # ── Step 5: Parse timestamp ──
    try:
        ts = int(timestamp_ms) / 1000
        message_timestamp = datetime.fromtimestamp(ts, tz=timezone.utc)
    except (ValueError, TypeError):
        message_timestamp = django_timezone.now()

    # ── Step 6: Write audit log ──
    audit_entry = AuditLog.objects.create(
        event=event,
        message_text=message_text[:10000],  # Truncate to fit model field if needed
        sent_by_staff=staff_user,
        sent_by_pax=pax_session,
        role=role,
        company=company,
        channel_type=channel_type,
        channel_name=channel_name,
        source="APP",  # Message originated in Mattermost app
        mattermost_post_id=post_id,
        delivered=True,
        timestamp=message_timestamp,
    )

    logger.info(
        f"Audit log created: {audit_entry.id} — "
        f"post={post_id[:8]}..., channel={channel_name}, user={user_id[:8]}..."
    )

    # ── Step 7: Return acknowledgment ──
    # Mattermost expects a 200 response. We can optionally return a message
    # that Mattermost will post back to the channel as the bot.
    return JsonResponse({
        "status": "ok",
        "audit_log_id": str(audit_entry.id),
    })
