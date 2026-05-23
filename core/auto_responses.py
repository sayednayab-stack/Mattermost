"""
Phase 10 — Auto Response Engine

Provides automated response messages for defined triggers throughout the
Rezolv platform. Used by auth views, WhatsApp bridge, and event lifecycle
to send consistent, pre-approved responses to users.

Usage:
    from core.auto_responses import get_auto_response, send_auto_response

    # Get response text:
    msg = get_auto_response("STAFF_WRONG_PASSWORD")

    # Send to channel or WhatsApp:
    send_auto_response("NEW_IRROPS_EVENT", context={
        "flight": "QR714",
        "pax_count": 247,
    }, channel="mm_channel_id")
"""

import logging

from django.conf import settings

logger = logging.getLogger(__name__)


AUTO_RESPONSES = {
    # ── PAX responses ──
    "PAX_UNKNOWN_NUMBER": (
        "Welcome! We couldn't find your booking. "
        "Please reply with your booking reference number (PNR) to get started."
    ),
    "PAX_WRONG_PNR": (
        "That does not match our records. "
        "Please check your booking reference and try again."
    ),
    "PAX_SESSION_EXPIRED": (
        "Your support session has closed. "
        "Please contact the airline directly for further assistance."
    ),
    "PAX_NO_AGENT": (
        "Thanks for reaching out. An agent will be with you shortly."
    ),
    "PAX_WINDOW_CLOSED": (
        "Your 24-hour WhatsApp window has closed. "
        "Please use the web support portal to continue the conversation."
    ),

    # ── Staff responses ──
    "STAFF_WRONG_PASSWORD": (
        "Incorrect email or password. Please try again."
    ),
    "STAFF_ACCOUNT_PENDING": (
        "Your account is pending approval. "
        "You will receive an email once activated."
    ),
    "STAFF_ACCOUNT_DEACTIVATED": (
        "Your account has been deactivated. "
        "Contact your administrator."
    ),
    "STAFF_TOKEN_EXPIRED": (
        "Your session has expired. Please log in again."
    ),
    "STAFF_NO_PERMISSION": (
        "You do not have permission to access this channel."
    ),

    # ── Event alerts to Rezolv Ops ──
    "NEW_IRROPS_EVENT": (
        "⚠️ New IRROPS — {flight} cancelled · {pax_count} PAX affected · "
        "Tap to activate protocol."
    ),
    "ALL_PAX_RESOLVED": (
        "✅ {flight} event closing — {pax_count}/{pax_count} PAX resolved · "
        "Ready to close?"
    ),
    "VIP_NOT_CONTACTED": (
        "⚠️ VIP alert — Seat {seat} passenger not reached in 30 minutes · "
        "PNR: {pnr}"
    ),
    "BUS_NOT_CHECKED_IN": (
        "⚠️ Bus {bus_id} has not checked in · "
        "Expected {expected_time} · Please update status."
    ),
    "HOTEL_CONFIRMATION_LATE": (
        "⚠️ Hotel confirmation overdue · {hotel_name} has not confirmed · "
        "Follow up needed."
    ),
}


def get_auto_response(trigger: str, context: dict | None = None) -> str:
    """
    Return the auto response text for a given trigger.

    Args:
        trigger: The trigger key (e.g. 'STAFF_WRONG_PASSWORD').
        context: Optional dict of format variables to interpolate.

    Returns:
        The formatted response message, or a fallback message if the
        trigger is unknown.

    Example:
        >>> get_auto_response("NEW_IRROPS_EVENT", {"flight": "QR714", "pax_count": 247})
        '⚠️ New IRROPS — QR714 cancelled · 247 PAX affected · Tap to activate protocol.'
    """
    template = AUTO_RESPONSES.get(trigger)
    if template is None:
        logger.warning(f"Unknown auto response trigger: {trigger}")
        return ""

    if context:
        try:
            return template.format(**context)
        except KeyError as e:
            logger.error(
                f"Missing context key for trigger '{trigger}': {e}. "
                f"Available keys: {list(context.keys())}"
            )
            return template
        except Exception as e:
            logger.error(
                f"Error formatting auto response '{trigger}': {e}"
            )
            return template

    return template


def send_auto_response(
    trigger: str,
    context: dict | None = None,
    channel: str | None = None,
    phone: str | None = None,
) -> str | None:
    """
    Send an auto response to either a Mattermost channel or WhatsApp number.

    Args:
        trigger: The trigger key (e.g. 'STAFF_WRONG_PASSWORD').
        context: Optional dict of format variables to interpolate.
        channel: Optional Mattermost channel ID to post to.
        phone: Optional WhatsApp phone number to send to.

    Returns:
        The response message text, or None if the trigger is unknown.

    Raises:
        ValueError: If neither channel nor phone is provided.
    """
    message = get_auto_response(trigger, context)
    if not message:
        return None

    if not channel and not phone:
        raise ValueError(
            "At least one of 'channel' or 'phone' must be provided."
        )

    # Send to Mattermost channel
    if channel:
        try:
            from core.mattermost import MattermostClient, MattermostError
            MattermostClient.post_message(
                channel_id=channel,
                message=message,
            )
            logger.info(
                f"Auto response '{trigger}' sent to channel {channel}"
            )
        except MattermostError as e:
            logger.error(
                f"Failed to send auto response '{trigger}' to channel {channel}: {e}"
            )

    # Send to WhatsApp
    if phone:
        try:
            from core.whatsapp import send_whatsapp_message
            send_whatsapp_message(
                phone_number=phone,
                message=message,
            )
            logger.info(
                f"Auto response '{trigger}' sent to WhatsApp {phone}"
            )
        except Exception as e:
            logger.error(
                f"Failed to send auto response '{trigger}' to WhatsApp {phone}: {e}"
            )

    return message
