"""
Serializers for the Rezolv API endpoints.

Organized by Phase/API group:
- Messages: send, history, broadcast
- Future phases will add their serializers here
"""
from rest_framework import serializers


# ── MESSAGE SERIALIZERS ──────────────────────────────────

class SendMessageSerializer(serializers.Serializer):
    """Validates the POST /api/messages/send request body."""

    channel_id = serializers.CharField(
        max_length=100,
        help_text="The Mattermost channel ID to post to.",
    )
    message = serializers.CharField(
        min_length=1,
        max_length=16383,  # Mattermost max message length
        help_text="The message text to send.",
    )
    event_id = serializers.CharField(
        max_length=50,
        help_text="The IRROPS event ID this message belongs to.",
    )


class SendMessageResponseSerializer(serializers.Serializer):
    """Response format for a successfully sent message."""

    post_id = serializers.CharField()
    timestamp = serializers.DateTimeField()


class MessageHistoryQuerySerializer(serializers.Serializer):
    """Query parameters for GET /api/messages/{channel_id}."""

    page = serializers.IntegerField(default=0, min_value=0)
    per_page = serializers.IntegerField(default=60, min_value=1, max_value=200)


class SenderInfoSerializer(serializers.Serializer):
    """Enriched sender information for a message."""

    name = serializers.CharField()
    role = serializers.CharField(allow_null=True)
    company = serializers.CharField(allow_null=True)


class MessageItemSerializer(serializers.Serializer):
    """A single message item in the history response."""

    id = serializers.CharField()
    text = serializers.CharField()
    sender = SenderInfoSerializer()
    timestamp = serializers.DateTimeField()


class MessageHistoryResponseSerializer(serializers.Serializer):
    """Response format for message history."""

    messages = MessageItemSerializer(many=True)


class BroadcastMessageSerializer(serializers.Serializer):
    """Validates the POST /api/messages/broadcast request body."""

    event_id = serializers.CharField(
        max_length=50,
        help_text="The IRROPS event to broadcast to.",
    )
    message = serializers.CharField(
        min_length=1,
        max_length=16383,
        help_text="The broadcast message text.",
    )
    audience = serializers.ListField(
        child=serializers.ChoiceField(
            choices=["PAX", "CREW", "OPS_AIRLINE", "OPS_HOTEL", "OPS_TRANSPORT", "ALL"]
        ),
        help_text="Which audience groups receive this broadcast.",
    )
    channels = serializers.ListField(
        child=serializers.ChoiceField(choices=["APP", "WHATSAPP"]),
        help_text="Which delivery channels to use (APP = Mattermost, WHATSAPP = Meta API).",
    )


class BroadcastMessageResponseSerializer(serializers.Serializer):
    """Response format for a broadcast message."""

    broadcast_id = serializers.CharField()
    delivered_app = serializers.IntegerField()
    delivered_wa = serializers.IntegerField()
    pending_wa = serializers.IntegerField()


# ── EVENT SERIALIZERS ────────────────────────────────────

class CreateEventSerializer(serializers.Serializer):
    """Validates the POST /api/events/create request body."""

    flight_number = serializers.CharField(
        max_length=10,
        help_text="Flight number (e.g. QR714).",
    )
    origin = serializers.CharField(
        max_length=4,
        help_text="Origin airport code (e.g. DXB).",
    )
    destination = serializers.CharField(
        max_length=4,
        help_text="Destination airport code (e.g. LHR).",
    )
    airline = serializers.CharField(
        max_length=100,
        help_text="Airline name (e.g. Qatar Airways).",
    )
    cancellation_reason = serializers.CharField(
        help_text="Reason for the disruption.",
    )
    pax_count = serializers.IntegerField(
        default=0,
        min_value=0,
        help_text="Number of affected passengers.",
    )
    vip_count = serializers.IntegerField(
        default=0,
        min_value=0,
        help_text="Number of VIP passengers affected.",
    )


class EventResponseSerializer(serializers.Serializer):
    """Response format for a created event."""

    event_id = serializers.CharField()
    channels = serializers.DictField(
        child=serializers.CharField(),
        help_text="Map of channel_type -> mattermost_channel_id",
    )
    channel_errors = serializers.ListField(
        child=serializers.DictField(),
        allow_null=True,
        required=False,
    )


class EventListQuerySerializer(serializers.Serializer):
    """Query parameters for GET /api/events."""

    status = serializers.ChoiceField(
        choices=["ACTIVE", "RESOLVED", "CLOSED", ""],
        default="",
        required=False,
        allow_blank=True,
        help_text="Filter by event status. Empty = all.",
    )
    page = serializers.IntegerField(default=0, min_value=0)
    per_page = serializers.IntegerField(default=20, min_value=1, max_value=100)


class EventDetailSerializer(serializers.Serializer):
    """Detailed event info for listing."""

    id = serializers.CharField()
    flight_number = serializers.CharField()
    origin = serializers.CharField()
    destination = serializers.CharField()
    airline = serializers.CharField()
    cancellation_reason = serializers.CharField()
    pax_count = serializers.IntegerField()
    vip_count = serializers.IntegerField()
    status = serializers.CharField()
    created_at = serializers.DateTimeField()
    resolved_at = serializers.DateTimeField(allow_null=True)
    closed_at = serializers.DateTimeField(allow_null=True)


# ── PAX SESSION SERIALIZERS ───────────────────────────────


class PaxSessionCreateSerializer(serializers.Serializer):
    """Validates POST /api/pax/sessions request body."""

    pnr = serializers.CharField(
        max_length=10,
        help_text="Passenger Name Record (e.g., QKL7RM).",
    )
    first_name = serializers.CharField(
        max_length=100,
        help_text="Passenger's first name.",
    )
    last_name = serializers.CharField(
        max_length=100,
        help_text="Passenger's last name.",
    )
    phone_number = serializers.CharField(
        max_length=20,
        required=False,
        allow_blank=True,
        help_text="Optional phone number for WhatsApp linking.",
    )
    event_id = serializers.CharField(
        max_length=50,
        help_text="The IRROPS event ID this passenger belongs to.",
    )
    source = serializers.ChoiceField(
        choices=["WEB", "WHATSAPP"],
        default="WEB",
        required=False,
        help_text="Source of the session creation.",
    )


class PaxSessionResponseSerializer(serializers.Serializer):
    """Response format for PAX session creation/login."""

    session_id = serializers.UUIDField()
    pnr = serializers.CharField()
    first_name = serializers.CharField()
    last_name = serializers.CharField()
    flight = serializers.CharField()
    event_id = serializers.CharField()
    mattermost_channel_id = serializers.CharField()
    pax_token = serializers.CharField(
        help_text="JWT token for PAX API authentication."
    )
    mm_token = serializers.CharField(
        required=False, allow_null=True,
        help_text="Mattermost personal access token for WebSocket connection."
    )
    expires_at = serializers.DateTimeField()
    status = serializers.CharField()


class PaxLoginSerializer(serializers.Serializer):
    """Validates POST /api/pax/login request body."""

    pnr = serializers.CharField(
        max_length=10,
        help_text="Passenger Name Record (e.g., QKL7RM).",
    )
    first_name = serializers.CharField(
        max_length=100,
        help_text="Passenger's first name.",
    )
    last_name = serializers.CharField(
        max_length=100,
        help_text="Passenger's last name.",
    )
    event_id = serializers.CharField(
        max_length=50,
        required=False,
        allow_blank=True,
        help_text="Optional event ID. If omitted, uses the most recent active event.",
    )
    source = serializers.ChoiceField(
        choices=["WEB", "WHATSAPP"],
        default="WEB",
        required=False,
        help_text="Source of the login.",
    )


class PaxSessionStatusResponseSerializer(serializers.Serializer):
    """Response format for PAX session status check."""

    session_id = serializers.UUIDField()
    pnr = serializers.CharField()
    first_name = serializers.CharField()
    last_name = serializers.CharField()
    flight = serializers.CharField()
    event_id = serializers.CharField()
    event_status = serializers.CharField()
    mattermost_channel_id = serializers.CharField(allow_null=True)
    status = serializers.CharField()
    is_expired = serializers.BooleanField()
    expires_at = serializers.DateTimeField()
    created_at = serializers.DateTimeField()


class PaxFlightResponseSerializer(serializers.Serializer):
    """Response format for PAX flight status and arrangements."""

    session_id = serializers.UUIDField()
    pnr = serializers.CharField()
    first_name = serializers.CharField()
    last_name = serializers.CharField()
    flight = serializers.CharField()
    origin = serializers.CharField()
    destination = serializers.CharField()
    airline = serializers.CharField()
    cancellation_reason = serializers.CharField()
    event_status = serializers.CharField()
    session_status = serializers.CharField()
    vip = serializers.BooleanField()
    created_at = serializers.DateTimeField()


# ── AUTH SERIALIZERS ──────────────────────────────────────


class StaffLoginSerializer(serializers.Serializer):
    """Validates POST /api/auth/login request body."""

    email = serializers.EmailField(
        help_text="Staff user email address.",
    )
    password = serializers.CharField(
        write_only=True,
        help_text="Account password.",
    )


class StaffLoginResponseSerializer(serializers.Serializer):
    """Response format for successful staff login."""

    access_token = serializers.CharField()
    refresh_token = serializers.CharField()
    mm_token = serializers.CharField(
        required=False, allow_null=True,
        help_text="Mattermost personal access token for WebSocket connection."
    )
    user = serializers.DictField(
        child=serializers.CharField(),
        help_text="User profile info (id, email, name, role, etc.).",
    )


class StaffRefreshSerializer(serializers.Serializer):
    """Validates POST /api/auth/refresh request body."""

    refresh_token = serializers.CharField(
        help_text="The refresh token obtained from login.",
    )


class StaffLogoutSerializer(serializers.Serializer):
    """Validates POST /api/auth/logout request body."""

    refresh_token = serializers.CharField(
        help_text="The refresh token to blacklist.",
    )


# ── STAFF CRUD SERIALIZERS ────────────────────────────────


class CreateStaffSerializer(serializers.Serializer):
    """Validates POST /api/staff request body."""

    email = serializers.EmailField(
        help_text="Staff user's email address (used as username).",
    )
    first_name = serializers.CharField(
        max_length=100,
        help_text="User's first name.",
    )
    last_name = serializers.CharField(
        max_length=100,
        help_text="User's last name.",
    )
    role = serializers.ChoiceField(
        choices=["REZOLV_OPS", "AIRLINE_OCC", "HOTEL", "TRANSPORT", "CREW"],
        help_text="Staff role assignment.",
    )
    company = serializers.CharField(
        max_length=200,
        help_text="Company or organization name.",
    )
    password = serializers.CharField(
        min_length=8,
        max_length=128,
        write_only=True,
        help_text="Initial password (min 8 characters).",
    )
    provision_mattermost = serializers.BooleanField(
        default=True,
        required=False,
        help_text="Whether to auto-provision a Mattermost account.",
    )


class UpdateStaffSerializer(serializers.Serializer):
    """Validates PUT /api/staff/{id} request body. All fields optional."""

    first_name = serializers.CharField(
        max_length=100, required=False,
        help_text="Updated first name.",
    )
    last_name = serializers.CharField(
        max_length=100, required=False,
        help_text="Updated last name.",
    )
    company = serializers.CharField(
        max_length=200, required=False,
        help_text="Updated company name.",
    )
    role = serializers.ChoiceField(
        choices=["REZOLV_OPS", "AIRLINE_OCC", "HOTEL", "TRANSPORT", "CREW"],
        required=False,
        help_text="Updated staff role.",
    )
    status = serializers.ChoiceField(
        choices=["PENDING", "ACTIVE", "DEACTIVATED"],
        required=False,
        help_text="Updated account status.",
    )
    password = serializers.CharField(
        min_length=8, max_length=128, required=False,
        write_only=True,
        help_text="New password (min 8 characters).",
    )


class StaffUserResponseSerializer(serializers.Serializer):
    """Response format for a single staff user."""

    id = serializers.CharField()
    email = serializers.EmailField()
    first_name = serializers.CharField()
    last_name = serializers.CharField()
    role = serializers.CharField()
    company = serializers.CharField()
    status = serializers.CharField()
    full_name = serializers.CharField()
    mattermost_id = serializers.CharField(allow_null=True)
    invited_by_email = serializers.CharField(allow_null=True)
    last_login = serializers.DateTimeField(allow_null=True)
    activated_at = serializers.DateTimeField(allow_null=True)
    created_at = serializers.DateTimeField()


# ── RBAC ADMIN SERIALIZERS ────────────────────────────────


class PermissionCheckSerializer(serializers.Serializer):
    """Validates POST /api/rbac/check request body."""

    role = serializers.ChoiceField(
        choices=["REZOLV_OPS", "AIRLINE_OCC", "HOTEL", "TRANSPORT", "CREW"],
        required=False,
        help_text="Role to check (alternative to user_id).",
    )
    user_id = serializers.CharField(
        required=False,
        help_text="User UUID to check permissions for (alternative to role).",
    )
    permission = serializers.ChoiceField(
        choices=[
            "can_broadcast",
            "can_view_all_pax",
            "can_delete_messages",
            "can_create_events",
            "can_manage_staff",
            "can_view_audit_log",
        ],
        required=False,
        help_text="Specific permission to check.",
    )
    channel_type = serializers.ChoiceField(
        choices=["OPS_AIRLINE", "OPS_HOTEL", "OPS_TRANSPORT", "OPS_CREW", "PAX", "BROADCAST"],
        required=False,
        help_text="Channel type to check access for.",
    )


class RoleAssignSerializer(serializers.Serializer):
    """Validates PUT /api/rbac/users/{id}/role request body."""

    role = serializers.ChoiceField(
        choices=["REZOLV_OPS", "AIRLINE_OCC", "HOTEL", "TRANSPORT", "CREW"],
        help_text="The new role to assign to the user.",
    )
    re_provision_mattermost = serializers.BooleanField(
        default=False,
        required=False,
        help_text="Whether to re-sync Mattermost channel memberships for the new role.",
    )


# ── AUDIT LOG SERIALIZERS ────────────────────────────────


class AuditLogQuerySerializer(serializers.Serializer):
    """Validates query parameters for GET /api/audit-logs."""

    event_id = serializers.CharField(
        max_length=50, required=False,
        help_text="Filter by IRROPS event ID.",
    )
    role = serializers.ChoiceField(
        choices=["REZOLV_OPS", "AIRLINE_OCC", "HOTEL", "TRANSPORT", "CREW", "PAX"],
        required=False,
        help_text="Filter by sender role.",
    )
    channel_type = serializers.ChoiceField(
        choices=["OPS_AIRLINE", "OPS_HOTEL", "OPS_TRANSPORT", "OPS_CREW", "PAX", "BROADCAST"],
        required=False,
        help_text="Filter by channel type.",
    )
    source = serializers.ChoiceField(
        choices=["APP", "WEB", "WHATSAPP"],
        required=False,
        help_text="Filter by message source.",
    )
    search = serializers.CharField(
        max_length=200, required=False,
        help_text="Text search on message content (case-insensitive).",
    )
    start_date = serializers.DateTimeField(
        required=False,
        help_text="Filter by timestamp >= this value (ISO 8601).",
    )
    end_date = serializers.DateTimeField(
        required=False,
        help_text="Filter by timestamp <= this value (ISO 8601).",
    )
    page = serializers.IntegerField(
        default=0, min_value=0,
        help_text="Page number (0-indexed).",
    )
    per_page = serializers.IntegerField(
        default=50, min_value=1, max_value=200,
        help_text="Items per page.",
    )


class AuditLogItemSerializer(serializers.Serializer):
    """Summary fields for an audit log entry in a list response."""

    id = serializers.UUIDField()
    event_id = serializers.CharField(allow_null=True)
    message_text = serializers.CharField()
    role = serializers.CharField(allow_null=True)
    company = serializers.CharField(allow_null=True)
    channel_type = serializers.CharField(allow_null=True)
    channel_name = serializers.CharField(allow_null=True)
    source = serializers.CharField()
    timestamp = serializers.DateTimeField()
    logged_at = serializers.DateTimeField()


class AuditLogDetailSerializer(serializers.Serializer):
    """Full detail of a single audit log entry."""

    id = serializers.UUIDField()
    event_id = serializers.CharField(allow_null=True)
    message_text = serializers.CharField()
    role = serializers.CharField(allow_null=True)
    company = serializers.CharField(allow_null=True)
    channel_type = serializers.CharField(allow_null=True)
    channel_name = serializers.CharField(allow_null=True)
    source = serializers.CharField()
    delivered = serializers.BooleanField()
    mattermost_post_id = serializers.CharField(allow_null=True)
    sent_by_staff_email = serializers.CharField(allow_null=True)
    sent_by_pax_pnr = serializers.CharField(allow_null=True)
    timestamp = serializers.DateTimeField()
    logged_at = serializers.DateTimeField()
