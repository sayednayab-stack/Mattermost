from django.contrib import admin
from .models import (
    StaffUser,
    PasswordResetToken,
    IrropsEvent,
    PaxSession,
    ChannelMap,
    AuditLog,
    WhatsAppSession,
)


@admin.register(StaffUser)
class StaffUserAdmin(admin.ModelAdmin):
    list_display = [
        "email", "full_name", "role", "company", "status",
        "invited_at", "last_login",
    ]
    list_filter = ["role", "status", "company"]
    search_fields = ["email", "first_name", "last_name", "company"]
    ordering = ["-created_at"]
    readonly_fields = [
        "id", "invited_at", "activated_at", "last_login", "created_at",
    ]
    fieldsets = (
        (None, {
            "fields": (
                "id", "email", "first_name", "last_name", "role",
                "company", "status", "mattermost_id",
            )
        }),
        ("Account Status", {
            "fields": (
                "invited_by", "invited_at", "activated_at", "last_login",
                "created_at",
            )
        }),
    )


@admin.register(PasswordResetToken)
class PasswordResetTokenAdmin(admin.ModelAdmin):
    list_display = ["user", "token", "expires_at", "used", "created_at"]
    list_filter = ["used"]
    search_fields = ["user__email", "token"]
    readonly_fields = ["id", "created_at"]


@admin.register(IrropsEvent)
class IrropsEventAdmin(admin.ModelAdmin):
    list_display = [
        "id", "flight_number", "origin", "destination", "airline",
        "pax_count", "vip_count", "status", "created_at",
    ]
    list_filter = ["status", "airline"]
    search_fields = ["id", "flight_number", "airline"]
    readonly_fields = ["created_at", "resolved_at", "closed_at"]


@admin.register(PaxSession)
class PaxSessionAdmin(admin.ModelAdmin):
    list_display = [
        "pnr", "first_name", "last_name", "flight", "event",
        "source", "status", "created_at", "expires_at",
    ]
    list_filter = ["source", "status"]
    search_fields = ["pnr", "first_name", "last_name", "flight"]
    readonly_fields = ["id", "created_at"]


@admin.register(ChannelMap)
class ChannelMapAdmin(admin.ModelAdmin):
    list_display = [
        "channel_name", "channel_type", "event", "mattermost_channel_id",
        "created_at",
    ]
    list_filter = ["channel_type"]
    search_fields = ["channel_name", "mattermost_channel_id"]
    readonly_fields = ["id", "created_at"]


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = [
        "timestamp", "event", "role", "company", "channel_type",
        "source", "delivered",
    ]
    list_filter = ["source", "delivered", "channel_type", "role"]
    search_fields = ["message_text", "channel_name"]
    readonly_fields = ["id", "logged_at"]
    date_hierarchy = "timestamp"


@admin.register(WhatsAppSession)
class WhatsAppSessionAdmin(admin.ModelAdmin):
    list_display = [
        "phone_number", "pax_session", "window_open",
        "last_message_at", "linked_at", "created_at",
    ]
    list_filter = ["window_open"]
    search_fields = ["phone_number"]
    readonly_fields = ["id", "created_at"]
