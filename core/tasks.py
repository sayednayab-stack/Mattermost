"""
Celery tasks for async operations in the Rezolv platform.

Includes:
- WhatsApp broadcast delivery
- PAX session expiry sweep
- Email notifications (welcome, password reset)
"""
import logging
from datetime import timedelta

from celery import shared_task
from django.utils import timezone
from django.conf import settings

logger = logging.getLogger(__name__)


# ── WHATSAPP BROADCAST ───────────────────────────────────

@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def send_broadcast_whatsapp(self, phone_number: str, message: str,
                             event_id: str) -> dict:
    """
    Send a broadcast message to a single PAX via WhatsApp.

    Called asynchronously when a broadcast is sent with WHATSAPP delivery channel.

    Returns:
        dict: { 'phone': str, 'delivered': bool, 'error': str|None }
    """
    from .models import WhatsAppSession

    try:
        session = WhatsAppSession.objects.get(phone_number=phone_number)

        if not session.window_open:
            logger.info(
                f"WhatsApp window closed for {phone_number}, "
                f"skipping free-form broadcast"
            )
            return {
                "phone": phone_number,
                "delivered": False,
                "error": "window_closed",
            }

        # Use the outgoing WhatsApp message helper
        from .whatsapp import send_whatsapp_message
        wa_message_id = send_whatsapp_message(
            phone_number=phone_number,
            message=message,
        )

        session.wa_message_id = wa_message_id
        session.last_message_at = timezone.now()
        session.save(update_fields=["wa_message_id", "last_message_at"])

        logger.info(f"WhatsApp broadcast delivered to {phone_number}")
        return {"phone": phone_number, "delivered": True, "error": None}

    except WhatsAppSession.DoesNotExist:
        logger.warning(f"No WhatsApp session found for {phone_number}")
        return {"phone": phone_number, "delivered": False, "error": "no_session"}
    except Exception as exc:
        logger.error(f"WhatsApp delivery failed for {phone_number}: {exc}")
        try:
            self.retry(exc=exc)
        except self.MaxRetriesExceededError:
            return {"phone": phone_number, "delivered": False, "error": str(exc)}


# ── PAX SESSION EXPIRY ───────────────────────────────────

@shared_task
def expire_pax_sessions():
    """
    Run every hour via Celery beat.
    Expires PAX sessions older than 7 days and deactivates their Mattermost users.
    """
    from .models import PaxSession
    from .mattermost import MattermostClient, MattermostError

    now = timezone.now()
    expired_sessions = PaxSession.objects.filter(
        status=PaxSession.StatusChoices.ACTIVE,
        expires_at__lte=now,
    )

    expired_count = 0
    for session in expired_sessions:
        session.status = PaxSession.StatusChoices.EXPIRED
        session.save(update_fields=["status"])

        # Deactivate the Mattermost user if provisioned
        if session.mattermost_user_id:
            try:
                MattermostClient.deactivate_user(session.mattermost_user_id)
            except MattermostError as e:
                logger.warning(
                    f"Failed to deactivate MM user for PAX {session.pnr}: {e}"
                )

        expired_count += 1

    logger.info(f"Expired {expired_count} PAX sessions")
    return expired_count


# ── EMAIL NOTIFICATIONS ──────────────────────────────────

@shared_task
def send_welcome_email(staff_user_id: str, reset_token: str):
    """
    Send a welcome email with a set-password link to a newly created staff account.

    Args:
        staff_user_id: The StaffUser UUID.
        reset_token: The password reset token string.
    """
    from .models import StaffUser
    from django.core.mail import send_mail

    try:
        user = StaffUser.objects.get(id=staff_user_id)
    except StaffUser.DoesNotExist:
        logger.error(f"Cannot send welcome email: StaffUser {staff_user_id} not found")
        return

    reset_url = f"{settings.FRONTEND_URL or 'http://localhost:3000'}/set-password?token={reset_token}"

    subject = "Welcome to Rezolv — Set Your Password"
    message = f"""
Hi {user.first_name},

Your Rezolv account has been created.

Role: {user.role}
Company: {user.company}

Please set your password using the link below (valid for 48 hours):
{reset_url}

If you did not expect this email, please ignore it.

— The Rezolv Team
"""

    try:
        send_mail(
            subject=subject,
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[user.email],
            fail_silently=False,
        )
        logger.info(f"Welcome email sent to {user.email}")
    except Exception as e:
        logger.error(f"Failed to send welcome email to {user.email}: {e}")


@shared_task
def send_password_reset_email(staff_user_id: str, reset_token: str):
    """
    Send a password reset email to a staff user.

    Args:
        staff_user_id: The StaffUser UUID.
        reset_token: The password reset token string.
    """
    from .models import StaffUser
    from django.core.mail import send_mail

    try:
        user = StaffUser.objects.get(id=staff_user_id)
    except StaffUser.DoesNotExist:
        logger.error(f"Cannot send reset email: StaffUser {staff_user_id} not found")
        return

    reset_url = f"{settings.FRONTEND_URL or 'http://localhost:3000'}/reset-password?token={reset_token}"

    subject = "Rezolv — Password Reset"
    message = f"""
Hi {user.first_name},

A password reset was requested for your Rezolv account.

Please reset your password using the link below (valid for 48 hours):
{reset_url}

If you did not request this, please ignore this email.

— The Rezolv Team
"""

    try:
        send_mail(
            subject=subject,
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[user.email],
            fail_silently=False,
        )
        logger.info(f"Password reset email sent to {user.email}")
    except Exception as e:
        logger.error(f"Failed to send reset email to {user.email}: {e}")
