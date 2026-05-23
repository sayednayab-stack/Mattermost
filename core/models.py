import uuid
from django.db import models
from django.contrib.auth.models import AbstractBaseUser
from django.utils import timezone
from datetime import timedelta

from core.managers import StaffUserManager


class StaffUser(AbstractBaseUser):
    class RoleChoices(models.TextChoices):
        REZOLV_OPS = "REZOLV_OPS", "Rezolv Ops"
        AIRLINE_OCC = "AIRLINE_OCC", "Airline OCC"
        HOTEL = "HOTEL", "Hotel"
        TRANSPORT = "TRANSPORT", "Transport"
        CREW = "CREW", "Crew"

    class StatusChoices(models.TextChoices):
        PENDING = "PENDING", "Pending"
        ACTIVE = "ACTIVE", "Active"
        DEACTIVATED = "DEACTIVATED", "Deactivated"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True)
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    role = models.CharField(
        max_length=20,
        choices=RoleChoices.choices,
    )
    company = models.CharField(max_length=200)
    status = models.CharField(
        max_length=20,
        choices=StatusChoices.choices,
        default=StatusChoices.PENDING,
    )
    mattermost_id = models.CharField(
        max_length=100, null=True, blank=True
    )
    invited_by = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True
    )
    invited_at = models.DateTimeField(auto_now_add=True)
    activated_at = models.DateTimeField(null=True, blank=True)
    last_login = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = StaffUserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["first_name", "last_name", "role", "company"]

    class Meta:
        db_table = "staff_users"
        verbose_name = "Staff User"
        verbose_name_plural = "Staff Users"

    def __str__(self):
        return f"{self.first_name} {self.last_name} ({self.email})"

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}"

    @property
    def is_staff(self):
        return self.status == self.StatusChoices.ACTIVE

    @property
    def is_superuser(self):
        return self.role == self.RoleChoices.REZOLV_OPS

    def has_perm(self, perm, obj=None):
        return self.is_superuser

    def has_module_perms(self, app_label):
        return self.is_superuser

    def activate(self):
        self.status = self.StatusChoices.ACTIVE
        self.activated_at = timezone.now()
        self.save(update_fields=["status", "activated_at"])

    def deactivate(self):
        self.status = self.StatusChoices.DEACTIVATED
        self.save(update_fields=["status"])


class PasswordResetToken(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        StaffUser, on_delete=models.CASCADE, related_name="password_reset_tokens"
    )
    token = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    used = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "password_reset_tokens"
        verbose_name = "Password Reset Token"
        verbose_name_plural = "Password Reset Tokens"

    def __str__(self):
        return f"Token for {self.user.email}"

    @property
    def is_expired(self):
        return timezone.now() >= self.expires_at

    @property
    def is_valid(self):
        return not self.used and not self.is_expired

    def mark_used(self):
        self.used = True
        self.save(update_fields=["used"])


class IrropsEvent(models.Model):
    class StatusChoices(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        RESOLVED = "RESOLVED", "Resolved"
        CLOSED = "CLOSED", "Closed"

    id = models.CharField(max_length=50, primary_key=True)
    flight_number = models.CharField(max_length=10)
    origin = models.CharField(max_length=4)
    destination = models.CharField(max_length=4)
    airline = models.CharField(max_length=100)
    cancellation_reason = models.TextField()
    pax_count = models.IntegerField(default=0)
    vip_count = models.IntegerField(default=0)
    status = models.CharField(
        max_length=20,
        choices=StatusChoices.choices,
        default=StatusChoices.ACTIVE,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "irrops_events"
        verbose_name = "IRROPS Event"
        verbose_name_plural = "IRROPS Events"

    def __str__(self):
        return self.id

    def resolve(self):
        self.status = self.StatusChoices.RESOLVED
        self.resolved_at = timezone.now()
        self.save(update_fields=["status", "resolved_at"])

    def close(self):
        self.status = self.StatusChoices.CLOSED
        self.closed_at = timezone.now()
        self.save(update_fields=["status", "closed_at"])


class PaxSession(models.Model):
    class SourceChoices(models.TextChoices):
        WEB = "WEB", "Web"
        WHATSAPP = "WHATSAPP", "WhatsApp"

    class StatusChoices(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        EXPIRED = "EXPIRED", "Expired"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    pnr = models.CharField(max_length=10)
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    phone_number = models.CharField(max_length=20, null=True, blank=True)
    flight = models.CharField(max_length=10)
    event = models.ForeignKey(
        IrropsEvent, on_delete=models.CASCADE, related_name="pax_sessions"
    )
    mattermost_channel_id = models.CharField(
        max_length=100, null=True, blank=True
    )
    mattermost_user_id = models.CharField(
        max_length=100, null=True, blank=True
    )
    source = models.CharField(max_length=10, choices=SourceChoices.choices)
    status = models.CharField(
        max_length=10,
        choices=StatusChoices.choices,
        default=StatusChoices.ACTIVE,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()

    class Meta:
        db_table = "pax_sessions"
        verbose_name = "PAX Session"
        verbose_name_plural = "PAX Sessions"

    def __str__(self):
        return f"{self.pnr} - {self.first_name} {self.last_name}"

    @property
    def is_expired(self):
        return timezone.now() >= self.expires_at

    def expire(self):
        self.status = self.StatusChoices.EXPIRED
        self.save(update_fields=["status"])


class ChannelMap(models.Model):
    class ChannelTypeChoices(models.TextChoices):
        OPS_AIRLINE = "OPS_AIRLINE", "Ops Airline"
        OPS_HOTEL = "OPS_HOTEL", "Ops Hotel"
        OPS_TRANSPORT = "OPS_TRANSPORT", "Ops Transport"
        OPS_CREW = "OPS_CREW", "Ops Crew"
        PAX = "PAX", "PAX"
        BROADCAST = "BROADCAST", "Broadcast"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event = models.ForeignKey(
        IrropsEvent, on_delete=models.CASCADE, related_name="channels"
    )
    channel_type = models.CharField(
        max_length=20, choices=ChannelTypeChoices.choices
    )
    mattermost_channel_id = models.CharField(
        max_length=100, unique=True
    )
    channel_name = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "channel_maps"
        verbose_name = "Channel Map"
        verbose_name_plural = "Channel Maps"
        unique_together = ["event", "channel_type"]

    def __str__(self):
        return f"{self.channel_name} ({self.channel_type})"


class AuditLog(models.Model):
    class SourceChoices(models.TextChoices):
        APP = "APP", "App"
        WEB = "WEB", "Web"
        WHATSAPP = "WHATSAPP", "WhatsApp"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event = models.ForeignKey(
        IrropsEvent, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="audit_logs"
    )
    message_text = models.TextField()
    sent_by_staff = models.ForeignKey(
        StaffUser, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="audit_logs"
    )
    sent_by_pax = models.ForeignKey(
        PaxSession, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="audit_logs"
    )
    role = models.CharField(max_length=20, null=True, blank=True)
    company = models.CharField(max_length=200, null=True, blank=True)
    channel_type = models.CharField(max_length=20, null=True, blank=True)
    channel_name = models.CharField(max_length=200, null=True, blank=True)
    source = models.CharField(max_length=10, choices=SourceChoices.choices)
    mattermost_post_id = models.CharField(
        max_length=100, null=True, blank=True
    )
    delivered = models.BooleanField(default=False)
    timestamp = models.DateTimeField()
    logged_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "audit_logs"
        verbose_name = "Audit Log"
        verbose_name_plural = "Audit Logs"
        ordering = ["-timestamp"]

    def __str__(self):
        return f"Log {self.id} - {self.timestamp}"


class WhatsAppSession(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    phone_number = models.CharField(max_length=20, unique=True)
    pax_session = models.ForeignKey(
        PaxSession, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="whatsapp_sessions"
    )
    wa_message_id = models.CharField(
        max_length=200, null=True, blank=True
    )
    window_open = models.BooleanField(default=True)
    last_message_at = models.DateTimeField(null=True, blank=True)
    linked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "whatsapp_sessions"
        verbose_name = "WhatsApp Session"
        verbose_name_plural = "WhatsApp Sessions"

    def __str__(self):
        return f"WA {self.phone_number}"


class WhatsAppPendingLink(models.Model):
    """
    Tracks WhatsApp users who are in the process of linking their
    phone number to a PAX session via PNR verification.

    Flow:
      1. Unknown number sends WhatsApp message
      2. System creates WAITING_PNR record
      3. User replies with PNR → status becomes WAITING_NAME
      4. User replies with last name → verify + link to PaxSession
      5. Record is deleted after successful linking
    """

    class StatusChoices(models.TextChoices):
        AWAITING_PNR = "AWAITING_PNR", "Awaiting PNR"
        AWAITING_NAME = "AWAITING_NAME", "Awaiting Name"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    phone = models.CharField(max_length=20, db_index=True)
    status = models.CharField(
        max_length=20,
        choices=StatusChoices.choices,
        default=StatusChoices.AWAITING_PNR,
    )
    pnr = models.CharField(max_length=10, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "whatsapp_pending_links"
        verbose_name = "WhatsApp Pending Link"
        verbose_name_plural = "WhatsApp Pending Links"

    def __str__(self):
        return f"{self.phone} ({self.status})"