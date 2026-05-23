"""
Phase 4 — Mattermost Client & Auto-Provisioning

A reusable Django service class for all Mattermost API calls.

Mattermost API v4 Reference: https://api.mattermost.com/
"""
import logging
from typing import Optional
from urllib.parse import urljoin

import requests
from django.conf import settings
from django.utils import timezone

from .models import StaffUser, IrropsEvent, ChannelMap, PaxSession
from .permissions import get_allowed_channel_types

logger = logging.getLogger(__name__)


# ── CUSTOM EXCEPTIONS ────────────────────────────────────

class MattermostError(Exception):
    """Base exception for Mattermost API errors."""

    def __init__(self, message: str, status_code: Optional[int] = None,
                 response_data: Optional[dict] = None):
        self.status_code = status_code
        self.response_data = response_data
        super().__init__(message)


class MattermostUserNotFound(MattermostError):
    """Raised when a user is not found in Mattermost."""
    pass


class MattermostChannelNotFound(MattermostError):
    """Raised when a channel is not found in Mattermost."""
    pass


class MattermostDuplicateError(MattermostError):
    """Raised when a resource (user, channel) already exists."""
    pass


# ── MATTERMOST CLIENT ────────────────────────────────────

class MattermostClient:
    """
    Service class wrapping the Mattermost REST API v4.

    Usage:
        client = MattermostClient()
        user_id = client.create_user(email, username, first_name, last_name)

    All methods raise MattermostError on failure.
    """

    BASE_URL = settings.MATTERMOST_URL.rstrip("/") + "/api/v4"
    BOT_TOKEN = settings.MATTERMOST_BOT_TOKEN
    TEAM_ID = settings.MATTERMOST_TEAM_ID

    # ── HTTP HELPERS ──────────────────────────────────

    @classmethod
    def _headers(cls, extra: Optional[dict] = None) -> dict:
        headers = {
            "Authorization": f"Bearer {cls.BOT_TOKEN}",
            "Content-Type": "application/json",
        }
        if extra:
            headers.update(extra)
        return headers

    @classmethod
    def _request(cls, method: str, path: str, **kwargs) -> dict:
        """
        Make an HTTP request to the Mattermost API and return parsed JSON.
        Raises MattermostError on non-2xx responses.
        """
        url = urljoin(cls.BASE_URL + "/", path.lstrip("/"))
        headers = cls._headers(kwargs.pop("headers", None))

        try:
            response = requests.request(
                method=method,
                url=url,
                headers=headers,
                timeout=30,
                **kwargs,
            )
        except requests.RequestException as e:
            logger.error(f"Mattermost request failed: {e}")
            raise MattermostError(f"Connection failed: {e}")

        if not response.ok:
            reason = f"Mattermost API error ({response.status_code})"
            try:
                data = response.json()
                reason = data.get("message", data.get("id", reason))
            except (ValueError, AttributeError):
                reason = response.text or reason

            logger.error(f"Mattermost {method} {path} -> {response.status_code}: {reason}")

            if response.status_code == 404:
                if "user" in path:
                    raise MattermostUserNotFound(reason, response.status_code, response.text)
                elif "channel" in path or "channels" in path:
                    raise MattermostChannelNotFound(reason, response.status_code, response.text)
            elif response.status_code == 409:
                raise MattermostDuplicateError(reason, response.status_code, response.text)

            raise MattermostError(reason, response.status_code, response.text)

        if response.status_code == 204:
            return {}
        return response.json()

    @classmethod
    def _get(cls, path: str, **kwargs) -> dict:
        return cls._request("GET", path, **kwargs)

    @classmethod
    def _post(cls, path: str, json: dict = None, **kwargs) -> dict:
        return cls._request("POST", path, json=json or {}, **kwargs)

    @classmethod
    def _put(cls, path: str, json: dict = None, **kwargs) -> dict:
        return cls._request("PUT", path, json=json or {}, **kwargs)

    @classmethod
    def _delete(cls, path: str, **kwargs) -> dict:
        return cls._request("DELETE", path, **kwargs)

    # ── USER MANAGEMENT ───────────────────────────────

    @classmethod
    def create_user(cls, email: str, username: str,
                    first_name: str, last_name: str) -> str:
        """
        Create a user in Mattermost.

        POST /api/v4/users

        Returns:
            str: The Mattermost user ID.

        Raises:
            MattermostDuplicateError: If the email or username already exists.
        """
        data = {
            "email": email,
            "username": username,
            "first_name": first_name,
            "last_name": last_name,
            # Generate a random password since this is a system-managed user.
            # The user will authenticate through Rezolv, not Mattermost directly.
            "password": cls._generate_password(),
        }
        result = cls._post("/users", json=data)
        user_id = result.get("id")
        if not user_id:
            raise MattermostError("Mattermost did not return a user ID")
        logger.info(f"Mattermost user created: {user_id} ({email})")
        return user_id

    @classmethod
    def deactivate_user(cls, mattermost_user_id: str) -> None:
        """
        Deactivate (soft delete) a user in Mattermost.

        DELETE /api/v4/users/{user_id}/active
        """
        try:
            cls._delete(f"/users/{mattermost_user_id}/active")
            logger.info(f"Mattermost user deactivated: {mattermost_user_id}")
        except MattermostUserNotFound:
            logger.warning(f"Mattermost user not found for deactivation: {mattermost_user_id}")

    @classmethod
    def get_user_token(cls, mattermost_user_id: str) -> str:
        """
        Create a personal access token for a Mattermost user.

        POST /api/v4/users/{user_id}/tokens

        Returns:
            str: The token string.
        """
        result = cls._post(f"/users/{mattermost_user_id}/tokens", json={
            "description": "Rezolv API access token",
        })
        token = result.get("token")
        if not token:
            raise MattermostError("Mattermost did not return a token")
        return token

    @classmethod
    def get_user_status(cls, mattermost_user_id: str) -> str:
        """
        Get the current status of a Mattermost user.

        GET /api/v4/users/{user_id}/status

        Returns:
            str: One of 'online', 'away', 'dnd', 'offline'.
        """
        result = cls._get(f"/users/{mattermost_user_id}/status")
        return result.get("status", "offline")

    # ── CHANNEL MANAGEMENT ────────────────────────────

    @classmethod
    def create_channel(cls, team_id: str, name: str,
                       display_name: str, private: bool = True) -> str:
        """
        Create a channel in Mattermost.

        POST /api/v4/channels

        Args:
            team_id: The Mattermost team ID.
            name: URL-friendly channel name (e.g. 'ops-airline-qr714-20250528').
            display_name: Human-readable channel name.
            private: True for private channel, False for public.

        Returns:
            str: The Mattermost channel ID.
        """
        data = {
            "team_id": team_id,
            "name": name,
            "display_name": display_name,
            "type": "P" if private else "O",
        }
        result = cls._post("/channels", json=data)
        channel_id = result.get("id")
        if not channel_id:
            raise MattermostError("Mattermost did not return a channel ID")
        logger.info(f"Mattermost channel created: {channel_id} ({name})")
        return channel_id

    @classmethod
    def add_to_channel(cls, mattermost_user_id: str,
                       mattermost_channel_id: str) -> None:
        """
        Add a user to a channel.

        POST /api/v4/channels/{channel_id}/members
        """
        try:
            cls._post(
                f"/channels/{mattermost_channel_id}/members",
                json={"user_id": mattermost_user_id},
            )
            logger.debug(f"User {mattermost_user_id} added to channel {mattermost_channel_id}")
        except MattermostDuplicateError:
            # User is already a member — that's fine
            logger.debug(f"User {mattermost_user_id} already in channel {mattermost_channel_id}")
        except MattermostChannelNotFound:
            logger.warning(f"Channel not found: {mattermost_channel_id}")

    @classmethod
    def remove_from_channel(cls, mattermost_user_id: str,
                            mattermost_channel_id: str) -> None:
        """
        Remove a user from a channel.

        DELETE /api/v4/channels/{channel_id}/members/{user_id}
        """
        try:
            cls._delete(
                f"/channels/{mattermost_channel_id}/members/{mattermost_user_id}"
            )
            logger.info(f"User {mattermost_user_id} removed from channel {mattermost_channel_id}")
        except MattermostChannelNotFound:
            logger.warning(f"Channel not found for removal: {mattermost_channel_id}")

    @classmethod
    def get_channel_members(cls, mattermost_channel_id: str) -> list:
        """
        Get all members of a channel.

        GET /api/v4/channels/{channel_id}/members

        Returns:
            list: List of member dicts with 'user_id' and other fields.
        """
        try:
            result = cls._get(f"/channels/{mattermost_channel_id}/members")
            return result if isinstance(result, list) else [result]
        except MattermostChannelNotFound:
            logger.warning(f"Channel not found: {mattermost_channel_id}")
            return []

    # ── MESSAGE MANAGEMENT ────────────────────────────

    @classmethod
    def post_message(cls, channel_id: str, message: str,
                     user_id: Optional[str] = None,
                     props: Optional[dict] = None) -> str:
        """
        Post a message to a channel.

        POST /api/v4/posts

        Args:
            channel_id: The Mattermost channel ID.
            message: The message text.
            user_id: Optional — post as a specific user (bot posts if omitted).
            props: Optional properties dict for attachments, etc.

        Returns:
            str: The post ID.
        """
        data = {
            "channel_id": channel_id,
            "message": message,
        }

        # When posting as the bot (no user_id), use a descriptive display name
        # instead of the generic bot name.
        # EnablePostUsernameOverride must be true in Mattermost config (it is).
        if not user_id:
            props = props or {}
            props.setdefault("override_username", "Rezolv System")

        if props:
            data["props"] = props
        if user_id:
            data["user_id"] = user_id

        result = cls._post("/posts", json=data)
        post_id = result.get("id")
        if not post_id:
            raise MattermostError("Mattermost did not return a post ID")
        return post_id

    @classmethod
    def get_channel_posts(cls, channel_id: str, page: int = 0,
                          per_page: int = 60) -> list:
        """
        Get posts from a channel.

        GET /api/v4/channels/{channel_id}/posts

        Args:
            channel_id: The Mattermost channel ID.
            page: Page number (0-indexed).
            per_page: Posts per page (max 200).

        Returns:
            list: List of post dicts.
        """
        try:
            result = cls._get(
                f"/channels/{channel_id}/posts",
                params={"page": page, "per_page": per_page},
            )
            # The posts endpoint returns { "order": [...], "posts": {...} }
            posts_dict = result.get("posts", {})
            return list(posts_dict.values())
        except MattermostChannelNotFound:
            logger.warning(f"Channel not found: {channel_id}")
            return []

    @classmethod
    def pin_post(cls, post_id: str) -> None:
        """
        Pin a post in its channel.

        POST /api/v4/posts/{post_id}/pin
        """
        cls._post(f"/posts/{post_id}/pin")

    @classmethod
    def delete_post(cls, post_id: str) -> None:
        """
        Delete a post.

        DELETE /api/v4/posts/{post_id}
        """
        cls._delete(f"/posts/{post_id}")
        logger.info(f"Post deleted: {post_id}")

    # ── FILE MANAGEMENT ───────────────────────────────

    @classmethod
    def upload_file(cls, channel_id: str, file_data: bytes,
                    filename: str) -> str:
        """
        Upload a file to a channel.

        POST /api/v4/files

        Args:
            channel_id: The Mattermost channel ID.
            file_data: Raw file bytes.
            filename: The name of the file.

        Returns:
            str: The file ID.
        """
        headers = cls._headers({"Content-Type": "multipart/form-data"})
        # For multipart uploads we don't set Content-Type manually;
        # requests will set it with the boundary.
        headers.pop("Content-Type")

        try:
            result = cls._post(
                "/files",
                headers=headers,
                files={
                    "files": (filename, file_data),
                    "channel_id": (None, channel_id),
                },
            )
        except requests.RequestException as e:
            raise MattermostError(f"File upload failed: {e}")

        file_infos = result.get("file_infos", [])
        if not file_infos:
            raise MattermostError("Mattermost did not return file info")
        return file_infos[0].get("id", "")

    @classmethod
    def get_file(cls, file_id: str) -> bytes:
        """
        Download a file from Mattermost.

        GET /api/v4/files/{file_id}

        Returns:
            bytes: The raw file data.
        """
        url = urljoin(cls.BASE_URL + "/", f"/files/{file_id}")
        headers = cls._headers()
        try:
            response = requests.get(url, headers=headers, timeout=30)
            response.raise_for_status()
            return response.content
        except requests.RequestException as e:
            raise MattermostError(f"File download failed: {e}")

    # ── HELPERS ───────────────────────────────────────

    @staticmethod
    def _generate_password(length: int = 32) -> str:
        """Generate a secure random password for system-managed Mattermost users."""
        import secrets
        import string
        alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
        return "".join(secrets.choice(alphabet) for _ in range(length))


# ── AUTO-PROVISIONING FUNCTIONS ──────────────────────────

def provision_staff_on_login(staff_user: StaffUser) -> None:
    """
    Called every time a staff member logs in.

    - Creates MM account if not exists.
    - Ensures they are in the correct channels for active events.
    """
    # Step 1: Create Mattermost user if not already provisioned
    if not staff_user.mattermost_id:
        username = staff_user.email.split("@")[0]
        mm_id = MattermostClient.create_user(
            email=staff_user.email,
            username=username,
            first_name=staff_user.first_name,
            last_name=staff_user.last_name,
        )
        staff_user.mattermost_id = mm_id
        staff_user.save(update_fields=["mattermost_id"])
        logger.info(f"Provisioned Mattermost user for {staff_user.email} (ID: {mm_id})")
    else:
        mm_id = staff_user.mattermost_id

    # Step 2: Get the channel types this role can access
    allowed_channel_types = get_allowed_channel_types(staff_user.role)

    # Step 3: Add user to all active event channels they should have access to
    active_events = IrropsEvent.objects.filter(status=IrropsEvent.StatusChoices.ACTIVE)

    for event in active_events:
        channels = ChannelMap.objects.filter(
            event=event,
            channel_type__in=allowed_channel_types,
        )
        for channel in channels:
            MattermostClient.add_to_channel(mm_id, channel.mattermost_channel_id)

    logger.info(
        f"Provisioning complete for {staff_user.email} — "
        f"{active_events.count()} active events, "
        f"{allowed_channel_types} channel types"
    )


def provision_pax_session(pax_session: PaxSession) -> tuple[str, str]:
    """
    Create a temporary Mattermost user and private channel for a PAX session.

    Called when a PAX logs in via PNR.

    If Mattermost is not configured (no TEAM_ID or BOT_TOKEN), this function
    falls back to "local mode" — generating synthetic IDs and storing messages
    via the local AuditLog instead of Mattermost.

    Args:
        pax_session: The newly created (unsaved or saved) PaxSession.

    Returns:
        tuple: (mattermost_user_id, mattermost_channel_id)

    Raises:
        MattermostError: If MM is configured but the API call fails.
    """
    import uuid

    mm_configured = bool(MattermostClient.TEAM_ID and MattermostClient.BOT_TOKEN)

    if not mm_configured:
        # ── Local mode: generate synthetic IDs ──
        mm_user_id = f"local-pax-{uuid.uuid4().hex[:12]}"
        channel_name = f"pax-{pax_session.pnr.lower()}"
        mm_channel_id = f"local-ch-{uuid.uuid4().hex[:12]}"

        # Create a ChannelMap entry so message views can find this channel.
        # Use update_or_create since the (event, channel_type) pair is unique.
        ChannelMap.objects.update_or_create(
            event=pax_session.event,
            channel_type=ChannelMap.ChannelTypeChoices.PAX,
            defaults={
                "mattermost_channel_id": mm_channel_id,
                "channel_name": channel_name,
            },
        )

        # Update the PAX session record
        pax_session.mattermost_user_id = mm_user_id
        pax_session.mattermost_channel_id = mm_channel_id
        pax_session.save(update_fields=["mattermost_user_id", "mattermost_channel_id"])

        logger.info(
            f"PAX session provisioned (local mode): PNR={pax_session.pnr}, "
            f"channel={mm_channel_id}"
        )

        return mm_user_id, mm_channel_id

    # ── Live mode: actual Mattermost API calls ──
    pnr_lower = pax_session.pnr.lower()
    flight_lower = pax_session.flight.lower()

    # Step 1: Create temporary MM user for this PAX
    mm_user_id = MattermostClient.create_user(
        email=f"pax-{pnr_lower}@rezolv.internal",
        username=f"pax-{pnr_lower}",
        first_name=pax_session.first_name,
        last_name=pax_session.last_name,
    )

    # Step 2: Create private PAX channel
    team_id = MattermostClient.TEAM_ID
    channel_name = f"pax-{pnr_lower}-{flight_lower}"
    display_name = f"PAX · {pax_session.pnr} · {pax_session.first_name} {pax_session.last_name}"

    mm_channel_id = MattermostClient.create_channel(
        team_id=team_id,
        name=channel_name,
        display_name=display_name,
        private=True,
    )

    # Create ChannelMap entry
    # Use update_or_create since the (event, channel_type) pair is unique.
    ChannelMap.objects.update_or_create(
        event=pax_session.event,
        channel_type=ChannelMap.ChannelTypeChoices.PAX,
        defaults={
            "mattermost_channel_id": mm_channel_id,
            "channel_name": channel_name,
        },
    )

    # Step 3: Add PAX user to their own channel
    MattermostClient.add_to_channel(mm_user_id, mm_channel_id)

    # Step 4: Add all active REZOLV_OPS agents to the PAX channel
    ops_agents = StaffUser.objects.filter(
        role=StaffUser.RoleChoices.REZOLV_OPS,
        status=StaffUser.StatusChoices.ACTIVE,
    )
    for ops_agent in ops_agents:
        if ops_agent.mattermost_id:
            MattermostClient.add_to_channel(ops_agent.mattermost_id, mm_channel_id)

    # Step 5: Post a welcome message from the system
    MattermostClient.post_message(
        channel_id=mm_channel_id,
        message=(
            f"PAX session opened for {pax_session.first_name} {pax_session.last_name} · "
            f"PNR {pax_session.pnr} · Flight {pax_session.flight}"
        ),
    )

    # Step 6: Update the PAX session record
    pax_session.mattermost_user_id = mm_user_id
    pax_session.mattermost_channel_id = mm_channel_id
    pax_session.save(update_fields=["mattermost_user_id", "mattermost_channel_id"])

    logger.info(
        f"PAX session provisioned: PNR={pax_session.pnr}, "
        f"MM user={mm_user_id}, MM channel={mm_channel_id}"
    )

    return mm_user_id, mm_channel_id
