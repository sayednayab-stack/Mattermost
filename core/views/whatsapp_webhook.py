"""
Phase 8 — WhatsApp Bridge: Incoming Webhook & PNR Linking

Handles incoming messages from Meta WhatsApp Business Cloud API and
manages the PNR linking flow for unknown phone numbers.

Endpoints:
  GET  /webhook/whatsapp    — Meta webhook verification (challenge response)
  POST /webhook/whatsapp    — Receive incoming WhatsApp messages

The PNR linking flow:
  1. Unknown number sends WhatsApp message
  2. System creates WhatsAppPendingLink with AWAITING_PNR status
  3. User replies with PNR → status becomes AWAITING_NAME
  4. User replies with last name → verify against PaxSession → link
"""

import json
import logging
from datetime import datetime, timezone

from django.conf import settings
from django.http import JsonResponse, HttpResponse
from django.utils import timezone as django_timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from core.models import (
    PaxSession,
    WhatsAppSession,
    WhatsAppPendingLink,
    AuditLog,
    IrropsEvent,
)
from core.mattermost import MattermostClient, MattermostError
from core.whatsapp import verify_webhook_signature, send_whatsapp_message
from core.auto_responses import get_auto_response

logger = logging.getLogger(__name__)


@csrf_exempt
@require_http_methods(["GET", "POST"])
def whatsapp_webhook(request):
    """
    Webhook endpoint for Meta WhatsApp Business Cloud API.

    GET  — Used by Meta for webhook verification (hub.challenge).
    POST — Receives incoming WhatsApp messages.

    Meta webhook setup:
        Callback URL: https://rezolv.dev/webhook/whatsapp
        Verify Token: WHATSAPP_VERIFY_TOKEN from settings
    """
    if request.method == "GET":
        return _handle_verification(request)

    return _handle_incoming_message(request)


def _handle_verification(request):
    """
    Handle Meta's webhook verification GET request.

    Meta sends:
        ?hub.mode=subscribe&hub.verify_token=<token>&hub.challenge=<challenge>

    If the verify_token matches WHATSAPP_VERIFY_TOKEN, we return the
    challenge value as a plain text response.
    """
    mode = request.GET.get("hub.mode", "")
    token = request.GET.get("hub.verify_token", "")
    challenge = request.GET.get("hub.challenge", "")

    expected_token = settings.WHATSAPP_VERIFY_TOKEN

    if mode == "subscribe" and token == expected_token and challenge:
        logger.info("WhatsApp webhook verified successfully")
        return HttpResponse(challenge, content_type="text/plain", status=200)

    logger.warning(
        f"WhatsApp webhook verification failed. "
        f"Expected token: {expected_token}, Got: {token}"
    )
    return JsonResponse(
        {"error": "Verification failed"},
        status=403,
    )


def _handle_incoming_message(request):
    """
    Handle an incoming WhatsApp message from Meta.

    Flow:
      1. Validate HMAC signature (if configured)
      2. Parse the incoming payload
      3. Extract phone number and message text
      4. Look up phone in WhatsAppSession table
      5. If found and active: post to PAX Mattermost channel
      6. If not found: handle unknown number (PNR linking flow)

    Meta sends:
    {
        "entry": [{
            "changes": [{
                "value": {
                    "messages": [{
                        "from":      "971501234567",
                        "text":      {"body": "my flight got cancelled help"},
                        "id":        "wamid.xxx123",
                        "timestamp": "1716900000"
                    }]
                }
            }]
        }]
    }
    """
    # ── Step 1: Validate HMAC signature ──
    signature = request.META.get("HTTP_X_HUB_SIGNATURE_256", "")
    if signature:
        if not verify_webhook_signature(request.body, signature):
            logger.warning("WhatsApp webhook HMAC signature mismatch")
            return JsonResponse(
                {"error": "Invalid signature"},
                status=403,
            )

    # ── Step 2: Parse the incoming payload ──
    try:
        payload = json.loads(request.body)
    except json.JSONDecodeError:
        logger.error("Invalid JSON in WhatsApp webhook payload")
        return JsonResponse(
            {"error": "Invalid JSON"},
            status=400,
        )

    # ── Step 3: Extract message details ──
    messages = _extract_messages(payload)
    if not messages:
        # This could be a status update, not a message — acknowledge silently
        return JsonResponse({"status": "ok"})

    for msg in messages:
        phone_number = msg.get("from", "")
        message_text = msg.get("text", {}).get("body", "")
        wa_message_id = msg.get("id", "")
        timestamp = msg.get("timestamp", "")

        if not phone_number or not message_text:
            continue

        logger.info(
            f"WhatsApp message from {phone_number}: "
            f"\"{message_text[:50]}\" (id={wa_message_id[:20]}...)"
        )

        # ── Step 4: Look up WhatsAppSession ──
        try:
            wa_session = WhatsAppSession.objects.get(phone_number=phone_number)
            _handle_known_number(wa_session, phone_number, message_text, wa_message_id)
        except WhatsAppSession.DoesNotExist:
            _handle_unknown_number(phone_number, message_text, wa_message_id)

    # ── Step 5: Acknowledge receipt ──
    # Meta expects a 200 response to confirm delivery
    return JsonResponse({"status": "ok"})


def _extract_messages(payload: dict) -> list:
    """Extract message entries from the Meta webhook payload."""
    messages = []
    try:
        for entry in payload.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})
                for msg in value.get("messages", []):
                    # Only process text messages
                    if "text" in msg:
                        messages.append(msg)
    except (KeyError, TypeError, AttributeError) as e:
        logger.warning(f"Failed to parse WhatsApp payload: {e}")

    return messages


def _handle_known_number(
    wa_session: WhatsAppSession,
    phone_number: str,
    message_text: str,
    wa_message_id: str,
):
    """
    Handle a message from a known WhatsApp number (has an active session).

    Posts the message to the PAX's Mattermost channel with a [WhatsApp] badge
    and updates the session's window timing.
    """
    pax_session = wa_session.pax_session
    if not pax_session or pax_session.status != PaxSession.StatusChoices.ACTIVE:
        logger.info(f"Known number {phone_number} but no active PAX session")
        # Session might have expired — send auto response
        auto_msg = get_auto_response("PAX_SESSION_EXPIRED")
        if auto_msg:
            send_whatsapp_message(phone_number, auto_msg)
        return

    # Update WhatsApp session state
    wa_session.last_message_at = django_timezone.now()
    wa_session.wa_message_id = wa_message_id
    wa_session.window_open = True
    wa_session.save(update_fields=["last_message_at", "wa_message_id", "window_open"])

    # Post message to Mattermost PAX channel with [WhatsApp] badge
    if pax_session.mattermost_channel_id:
        prefixed_message = f"[WhatsApp] {message_text}"
        try:
            MattermostClient.post_message(
                channel_id=pax_session.mattermost_channel_id,
                message=prefixed_message,
            )
        except MattermostError as e:
            logger.error(
                f"Failed to post WhatsApp message to MM channel "
                f"{pax_session.mattermost_channel_id}: {e}"
            )

    # Write to audit log
    AuditLog.objects.create(
        event=pax_session.event,
        message_text=message_text,
        sent_by_pax=pax_session,
        role="PAX",
        channel_type="PAX",
        source="WHATSAPP",
        mattermost_post_id=wa_message_id,
        delivered=True,
        timestamp=django_timezone.now(),
    )


def _handle_unknown_number(
    phone_number: str,
    message_text: str,
    wa_message_id: str,
):
    """
    Handle a message from an unknown WhatsApp number.

    Implements the PNR linking flow:
      1. First message: Create pending link, ask for PNR
      2. Reply with PNR: Ask for last name
      3. Reply with last name: Verify against PaxSession, link phone
    """
    # Check if there's an existing pending link for this phone
    pending = WhatsAppPendingLink.objects.filter(
        phone=phone_number,
        status=WhatsAppPendingLink.StatusChoices.AWAITING_PNR,
    ).first()

    if not pending:
        # Check if they're at the name stage
        pending = WhatsAppPendingLink.objects.filter(
            phone=phone_number,
            status=WhatsAppPendingLink.StatusChoices.AWAITING_NAME,
        ).first()

    if not pending:
        # ── Step 1: First contact — ask for PNR ──
        WhatsAppPendingLink.objects.create(
            phone=phone_number,
            status=WhatsAppPendingLink.StatusChoices.AWAITING_PNR,
        )
        auto_msg = get_auto_response("PAX_UNKNOWN_NUMBER")
        if auto_msg:
            send_whatsapp_message(phone_number, auto_msg)

        logger.info(f"Created pending PNR link for {phone_number}")
        return

    if pending.status == WhatsAppPendingLink.StatusChoices.AWAITING_PNR:
        # ── Step 2: User replied with a PNR — ask for last name ──
        pnr = message_text.strip().upper()

        # Simple PNR validation (alphanumeric, 4-10 chars)
        if not pnr or not (4 <= len(pnr) <= 10):
            auto_msg = get_auto_response("PAX_WRONG_PNR")
            if auto_msg:
                send_whatsapp_message(phone_number, auto_msg)
            return

        pending.pnr = pnr
        pending.status = WhatsAppPendingLink.StatusChoices.AWAITING_NAME
        pending.save(update_fields=["pnr", "status"])

        send_whatsapp_message(
            phone_number,
            "Thanks! Now, can you please confirm your last name?",
        )
        logger.info(f"PNR received: {pnr}, asking for last name from {phone_number}")
        return

    if pending.status == WhatsAppPendingLink.StatusChoices.AWAITING_NAME:
        # ── Step 3: User replied with their last name — verify and link ──
        last_name = message_text.strip()
        pnr = pending.pnr

        # Find matching PaxSession
        session = PaxSession.objects.filter(
            pnr=pnr,
            last_name__iexact=last_name,
            status=PaxSession.StatusChoices.ACTIVE,
        ).first()

        if not session:
            # Try case-insensitive contains as fallback
            session = PaxSession.objects.filter(
                pnr=pnr,
                status=PaxSession.StatusChoices.ACTIVE,
            ).first()

            if session and session.last_name.lower() != last_name.lower():
                session = None  # Name doesn't match

        if not session:
            # Name doesn't match — send error
            send_whatsapp_message(
                phone_number,
                "That doesn't match our records. "
                "Please check your booking reference and last name, "
                "or contact Qatar Airways directly for assistance.",
            )
            pending.delete()
            logger.info(f"PNR {pnr} + last name mismatch for {phone_number}")
            return

        # ── Link the phone number to the session ──
        # Create or update WhatsAppSession
        wa_session, created = WhatsAppSession.objects.update_or_create(
            phone_number=phone_number,
            defaults={
                "pax_session": session,
                "window_open": True,
                "last_message_at": django_timezone.now(),
                "linked_at": django_timezone.now(),
            },
        )

        # Update PaxSession with phone number
        if not session.phone_number:
            session.phone_number = phone_number
            session.source = PaxSession.SourceChoices.WHATSAPP
            session.save(update_fields=["phone_number", "source"])

        # Delete the pending link record
        pending.delete()

        send_whatsapp_message(
            phone_number,
            f"Got it {session.first_name}! "
            "I can see your booking. "
            "How can I help you today?",
        )

        logger.info(
            f"WhatsApp number {phone_number} linked to PAX session {session.id} "
            f"(PNR={pnr})"
        )
