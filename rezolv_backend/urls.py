from django.contrib import admin
from django.urls import path, include
from django.views.generic import TemplateView
from django.conf import settings
from django.conf.urls.static import static

from core.views.messages import (
    SendMessageView,
    MessageDetailView,
    BroadcastMessageView,
    PinMessageView,
)
from core.views.events import (
    EventCreateView,
    EventListView,
    EventResolveView,
    EventCloseView,
)
from core.views.channels import (
    UserChannelListView,
    ChannelMembersView,
)
from core.views.pax import (
    PaxSessionCreateView,
    PaxLoginView,
    PaxSessionStatusView,
    PaxSessionExpireView,
    PaxFlightView,
)
from core.views.auth import (
    StaffLoginView,
    StaffLogoutView,
)
from core.views.staff import (
    StaffCreateView,
    StaffListView,
    StaffDetailView,
)
from core.views.staff_auth import (
    SetPasswordView,
    PasswordResetRequestView,
)
from core.views.staff_import import StaffImportView
from core.views.rbac import (
    RoleListView,
    PermissionCheckView,
    UserRoleAssignView,
)
from core.views.webhooks import mattermost_webhook
from core.views.whatsapp_webhook import whatsapp_webhook
from core.views.audit_log import (
    AuditLogListView,
    AuditLogDetailView,
)
from core.views.audit_export import AuditLogExportView
from rest_framework_simplejwt.views import TokenRefreshView

urlpatterns = [
    path("admin/", admin.site.urls),
    # ── Test UI ───────────────────────────────────────────────
    path("", TemplateView.as_view(template_name="test_ui.html"), name="test-ui"),
    # ── Phase 5 — Channel Management APIs ─────────────────────
    path("api/events/create", EventCreateView.as_view(), name="event-create"),
    path("api/events", EventListView.as_view(), name="event-list"),
    path("api/events/<str:event_id>/resolve", EventResolveView.as_view(), name="event-resolve"),
    path("api/events/<str:event_id>/close", EventCloseView.as_view(), name="event-close"),
    path("api/channels", UserChannelListView.as_view(), name="channel-list"),
    path("api/channels/<str:channel_id>/members", ChannelMembersView.as_view(), name="channel-members"),
    # ── Phase 7 — PAX Session Management ──────────────────────
    path("api/pax/sessions", PaxSessionCreateView.as_view(), name="pax-session-create"),
    path("api/pax/sessions/<uuid:session_id>", PaxSessionStatusView.as_view(), name="pax-session-status"),
    path("api/pax/sessions/<uuid:session_id>/expire", PaxSessionExpireView.as_view(), name="pax-session-expire"),
    path("api/pax/login", PaxLoginView.as_view(), name="pax-login"),
    path("api/pax/flight", PaxFlightView.as_view(), name="pax-flight"),
    # ── Phase 2 — Auth API Endpoints ─────────────────────────
    path("api/auth/login", StaffLoginView.as_view(), name="auth-login"),
    path("api/auth/refresh", TokenRefreshView.as_view(), name="auth-refresh"),
    path("api/auth/logout", StaffLogoutView.as_view(), name="auth-logout"),
    path("api/auth/staff/set-password", SetPasswordView.as_view(), name="auth-set-password"),
    path("api/auth/staff/reset-password", PasswordResetRequestView.as_view(), name="auth-reset-password"),
    # ── Phase 2 — Staff CRUD ──────────────────────────────────
    path("api/staff", StaffCreateView.as_view(), name="staff-create"),
    path("api/staff/list", StaffListView.as_view(), name="staff-list"),
    path("api/staff/<uuid:staff_id>", StaffDetailView.as_view(), name="staff-detail"),
    # ── Phase 3 — RBAC Admin ──────────────────────────────────
    path("api/rbac/roles", RoleListView.as_view(), name="rbac-roles"),
    path("api/rbac/check", PermissionCheckView.as_view(), name="rbac-check"),
    path("api/rbac/users/<uuid:user_id>/role", UserRoleAssignView.as_view(), name="rbac-user-role"),
    # ── Phase 6 — Message Flow APIs ──────────────────────────
    path("api/messages/send", SendMessageView.as_view(), name="message-send"),
    path("api/messages/broadcast", BroadcastMessageView.as_view(), name="message-broadcast"),
    path("api/messages/<str:identifier>/pin", PinMessageView.as_view(), name="message-pin"),
    path("api/messages/<str:identifier>", MessageDetailView.as_view(), name="message-detail"),
    # ── Phase 2 — Admin: Staff Management ─────────────────────
    path("api/admin/staff/import", StaffImportView.as_view(), name="staff-import"),
    # ── Phase 8 — WhatsApp Webhook (Meta calls this) ──────────
    path("webhook/whatsapp", whatsapp_webhook, name="wa-webhook"),
    # ── Phase 9 — Mattermost Webhook Receiver ─────────────────
    path("api/webhooks/mattermost", mattermost_webhook, name="mm-webhook"),
    # ── Phase 9 — Audit Log Query ─────────────────────────────
    path("api/audit-logs", AuditLogListView.as_view(), name="audit-log-list"),
    path("api/audit-logs/export", AuditLogExportView.as_view(), name="audit-log-export"),
    path("api/audit-logs/<uuid:log_id>", AuditLogDetailView.as_view(), name="audit-log-detail"),
]

if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
    urlpatterns += static("/static/", document_root=settings.BASE_DIR / "static")
