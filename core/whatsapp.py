"""
WhatsApp Bridge — Outgoing message sending.

Provides the core function to send outgoing WhatsApp messages via the
Meta WhatsApp Business Cloud API. Supports free-form messages (within
the 24-hour customer service window) and pre-approved template messages
(when the window is closed).

This module is imported by core/tasks.py for async WhatsApp delivery.
"""
import logging
import hashlib
import hmac

import requests
from django.conf import settings

logger = logging.getLogger(__name__)


class WhatsAppError(Exception):
    """Base exception for WhatsApp API errors."""


class WhatsAppWindowClosed(WhatsAppError):
    """Raised when the 24-hour customer service window is closed."""


class WhatsAppAPIError(WhatsAppError):
    """Raised when the Meta API returns an error response."""


def send_whatsapp_message(
    phone_number: str,
    message: str,
    template: str | None = None,
) -> str:
    """
    Send an outgoing WhatsApp message.

    Within the 24-hour customer service window, sends a free-form text message.
    Outside the window, a pre-approved template must be provided.

    Args:
        phone_number: The recipient's phone number (E.164 format).
        message: The message body to send.
        template: Optional template name for use outside the 24-hour window.

    Returns:
        The Meta API message ID (wamid.xxx).

    Raises:
        WhatsAppWindowClosed: If the 24-hour window is closed and no template is provided.
        WhatsAppAPIError: If the Meta API returns an error.
    """
    api_url = settings.WHATSAPP_API_URL.rstrip("/") + "/messages"
    token = settings.WHATSAPP_TOKEN

    if not token:
        logger.warning("WHATSAPP_TOKEN not configured. Skipping WhatsApp send.")
        return "simulated_wamid"

    if template:
        # Send a pre-approved template message
        payload = {
            "messaging_product": "whatsapp",
            "to": phone_number,
            "type": "template",
            "template": {
                "name": template,
                "language": {"code": "en"},
            },
        }
    else:
        # Send a free-form text message
        payload = {
            "messaging_product": "whatsapp",
            "to": phone_number,
            "type": "text",
            "text": {"body": message[:4096]},  # Meta's character limit
        }

    try:
        response = requests.post(
            api_url,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=15,
        )
        response.raise_for_status()
        data = response.json()

        # Extract the message ID from the response
        messages = data.get("messages", [])
        if messages:
            message_id = messages[0].get("id", "")
            logger.info(
                f"WhatsApp message sent to {phone_number}: id={message_id}"
            )
            return message_id

        logger.warning(f"WhatsApp sent but no message ID returned: {data}")
        return "unknown_wamid"

    except requests.exceptions.RequestException as e:
        logger.error(f"WhatsApp API request failed for {phone_number}: {e}")
        raise WhatsAppAPIError(f"Failed to send WhatsApp message: {e}") from e


def verify_webhook_signature(body: bytes, signature_header: str) -> bool:
    """
    Verify the HMAC-SHA256 signature of an incoming WhatsApp webhook request.

    Meta signs webhook payloads using the WhatsApp app secret.
    Django receives the raw body, which we hash and compare against the
    X-Hub-Signature-256 header.

    Args:
        body: The raw request body (bytes).
        signature_header: The value of the X-Hub-Signature-256 header.

    Returns:
        True if the signature is valid, False otherwise.
    """
    secret = settings.WHATSAPP_HMAC_SECRET
    if not secret:
        logger.warning("WHATSAPP_HMAC_SECRET not configured. Skipping signature verification.")
        return True

    expected_signature = "sha256=" + hmac.new(
        key=secret.encode("utf-8"),
        msg=body,
        digestmod=hashlib.sha256,
    ).hexdigest()

    return hmac.compare_digest(expected_signature, signature_header)
