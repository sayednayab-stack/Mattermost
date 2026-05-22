"use client";

import { useState, useEffect, useCallback, useRef } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";

/* ─── Helpers ─────────────────────────────────── */

const api = (path, options = {}) =>
  fetch(`/api${path}`, {
    headers: { "Content-Type": "application/json", ...options.headers },
    ...options,
  }).then((r) => {
    if (!r.ok) return r.json().then((e) => Promise.reject(e));
    return r.json();
  });

function timeAgo(dateStr) {
  if (!dateStr) return "";
  const diff = Date.now() - new Date(dateStr).getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  return `${Math.floor(hrs / 24)}d ago`;
}

function formatTime(dateStr) {
  if (!dateStr) return "";
  const d = new Date(dateStr);
  return d.toLocaleTimeString("en-US", {
    hour: "2-digit",
    minute: "2-digit",
  });
}

function formatDate(dateStr) {
  if (!dateStr) return "";
  const d = new Date(dateStr);
  return d.toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

/* ─── Main Page ───────────────────────────────── */

export default function EventDetailPage() {
  const params = useParams();
  const eventId = params.eventId;

  const [event, setEvent] = useState(null);
  const [channels, setChannels] = useState([]);
  const [messages, setMessages] = useState([]);
  const [selectedChannel, setSelectedChannel] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loadingMessages, setLoadingMessages] = useState(false);
  const [error, setError] = useState(null);
  const [channelSearch, setChannelSearch] = useState("");
  const [messageInput, setMessageInput] = useState("");
  const [sending, setSending] = useState(false);
  const [sendError, setSendError] = useState(null);
  const messagesEndRef = useRef(null);

  /* ── Fetch event info + channels ── */
  const loadEvent = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      // Fetch all events to find this one
      const evData = await api("/events");
      const allEvents = evData.events ?? [];
      const found = allEvents.find((e) => e.id === eventId);
      if (!found) {
        setError(`Event "${eventId}" not found.`);
        setLoading(false);
        return;
      }
      setEvent(found);

      // Fetch channels for this event
      const chData = await api(`/channels?event_id=${encodeURIComponent(eventId)}`);
      setChannels(chData.channels ?? []);
    } catch (e) {
      setError(
        typeof e === "object" && e.detail
          ? e.detail
          : "Failed to load event details."
      );
    }
    setLoading(false);
  }, [eventId]);

  useEffect(() => {
    loadEvent();
  }, [loadEvent]);

  /* ── Fetch messages for selected channel ── */
  const loadMessages = useCallback(async (channelId) => {
    setLoadingMessages(true);
    try {
      const data = await api(`/messages/${channelId}`);
      setMessages(data.messages ?? []);
    } catch {
      setMessages([]);
    }
    setLoadingMessages(false);
  }, []);

  /* ── Send message ── */
  const sendMessage = useCallback(async () => {
    const text = messageInput.trim();
    if (!text || !selectedChannel) return;

    setSending(true);
    setSendError(null);

    try {
      await api("/messages/send", {
        method: "POST",
        body: JSON.stringify({
          channel_id: selectedChannel.id,
          message: text,
          event_id: eventId,
        }),
      });
      setMessageInput("");
      // Refresh messages after sending
      loadMessages(selectedChannel.id);
    } catch (e) {
      setSendError(
        typeof e === "object" && e.error
          ? e.error
          : "Failed to send message."
      );
    }
    setSending(false);
  }, [messageInput, selectedChannel, eventId, loadMessages]);

  /* ── Keyboard shortcut ── */
  const handleKeyDown = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  };

  /* ── Auto-scroll to bottom on new messages ── */
  useEffect(() => {
    if (messagesEndRef.current) {
      messagesEndRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [messages]);

  const handleChannelClick = (ch) => {
    setSelectedChannel(ch);
    setMessages([]);
    loadMessages(ch.id);
  };

  /* ── Filter channels by search ── */
  const filteredChannels = channels.filter((ch) => {
    if (!channelSearch) return true;
    const q = channelSearch.toLowerCase();
    return (
      ch.name?.toLowerCase().includes(q) ||
      ch.type?.toLowerCase().includes(q) ||
      ch.flight_number?.toLowerCase().includes(q)
    );
  });

  /* ── Loading / Error ── */
  if (loading) {
    return (
      <div className="app">
        <div className="loading">Loading event details…</div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="app">
        <Link
          href="/"
          style={{
            color: "var(--accent)",
            textDecoration: "none",
            fontSize: "0.85rem",
            display: "inline-flex",
            alignItems: "center",
            gap: "0.3rem",
            marginBottom: "1.5rem",
          }}
        >
          ← Back to Dashboard
        </Link>
        <div
          className="card"
          style={{ borderColor: "var(--red)", color: "var(--red)" }}
        >
          {error}
        </div>
      </div>
    );
  }

  /* ─── Render ────────────────────────────────── */

  const statusColor =
    event.status === "ACTIVE"
      ? "var(--green)"
      : event.status === "RESOLVED"
        ? "var(--yellow)"
        : "var(--red)";

  return (
    <div className="app">
      {/* ── Back + Header ──────────────────────── */}
      <Link
        href="/"
        style={{
          color: "var(--accent)",
          textDecoration: "none",
          fontSize: "0.85rem",
          display: "inline-flex",
          alignItems: "center",
          gap: "0.3rem",
          marginBottom: "0.75rem",
        }}
      >
        ← Back to Dashboard
      </Link>

      <div className="event-detail-header">
        <div className="event-detail-title">
          <span
            className="status-dot"
            style={{ width: 12, height: 12, background: statusColor }}
          />
          <div>
            <h1>{event.flight_number}</h1>
            <p className="event-detail-route">
              {event.origin} → {event.destination}
            </p>
          </div>
        </div>
        <span
          className="event-status"
          style={{
            background: `${statusColor}22`,
            color: statusColor,
            fontSize: "0.75rem",
            padding: "0.3rem 0.75rem",
          }}
        >
          {event.status}
        </span>
      </div>

      {/* ── Event Meta ─────────────────────────── */}
      <div className="card event-meta-card">
        <div className="event-meta-grid">
          <div>
            <div className="meta-label">Airline</div>
            <div className="meta-value">{event.airline}</div>
          </div>
          <div>
            <div className="meta-label">Cancellation</div>
            <div className="meta-value">{event.cancellation_reason}</div>
          </div>
          <div>
            <div className="meta-label">Passengers</div>
            <div className="meta-value">{event.pax_count?.toLocaleString()}</div>
          </div>
          <div>
            <div className="meta-label">VIP</div>
            <div className="meta-value">{event.vip_count}</div>
          </div>
          <div>
            <div className="meta-label">Created</div>
            <div className="meta-value">
              {formatDate(event.created_at)} {formatTime(event.created_at)}
            </div>
          </div>
          {event.resolved_at && (
            <div>
              <div className="meta-label">Resolved</div>
              <div className="meta-value">
                {formatDate(event.resolved_at)} {formatTime(event.resolved_at)}
              </div>
            </div>
          )}
          {event.closed_at && (
            <div>
              <div className="meta-label">Closed</div>
              <div className="meta-value">
                {formatDate(event.closed_at)} {formatTime(event.closed_at)}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* ── Channels + Messages Split View ──────── */}
      <div className="split-view">
        {/* ── Channels Panel ────────────────────── */}
        <div className="split-panel channels-panel">
          <div className="channel-list-header">
            <h2>Channels</h2>
            <span className="badge">{channels.length}</span>
          </div>

          <input
            type="text"
            className="channel-search"
            placeholder="Filter channels…"
            value={channelSearch}
            onChange={(e) => setChannelSearch(e.target.value)}
          />

          <div className="channel-list">
            {filteredChannels.length === 0 ? (
              <div className="loading" style={{ padding: "1rem" }}>
                {channelSearch ? "No matching channels." : "No channels found."}
              </div>
            ) : (
              filteredChannels.map((ch) => (
                <button
                  key={ch.id}
                  className={`channel-item ${
                    selectedChannel?.id === ch.id ? "active" : ""
                  }`}
                  onClick={() => handleChannelClick(ch)}
                >
                  <div className="channel-icon">
                    {ch.type === "BROADCAST" ? "📢" : "💬"}
                  </div>
                  <div className="channel-info">
                    <div className="channel-name">
                      {ch.type?.replace(/_/g, " ").toLowerCase()}
                    </div>
                    <div className="channel-event">
                      {ch.flight_number}
                    </div>
                  </div>
                </button>
              ))
            )}
          </div>
        </div>

        {/* ── Messages Panel ────────────────────── */}
        <div className="split-panel messages-panel">
          {!selectedChannel ? (
            <div className="messages-placeholder">
              <div className="placeholder-icon">💬</div>
              <div className="placeholder-text">
                Select a channel to view messages
              </div>
            </div>
          ) : (
            <>
              <div className="messages-header">
                <h2>
                  {selectedChannel.type?.replace(/_/g, " ").toLowerCase()}
                </h2>
                <div
                  className="refresh-btn"
                  onClick={() => {
                    setMessages([]);
                    loadMessages(selectedChannel.id);
                  }}
                >
                  ↻
                </div>
              </div>

              <div className="messages-list">
                {loadingMessages ? (
                  <div className="loading">Loading messages…</div>
                ) : messages.length === 0 ? (
                  <div className="loading" style={{ padding: "2rem 1rem" }}>
                    No messages in this channel yet.
                  </div>
                ) : (
                  messages.map((msg) => (
                    <div className="message-item" key={msg.id}>
                      <div className="message-sender">
                        <span className="message-author">
                          {msg.sender?.name || "Unknown"}
                        </span>
                        <span className="message-role">
                          {msg.sender?.role
                            ? msg.sender.role.replace(/_/g, " ").toLowerCase()
                            : ""}
                        </span>
                        <span className="message-time">
                          {formatTime(msg.timestamp)}
                        </span>
                      </div>
                      <div className="message-text">{msg.text}</div>
                    </div>
                  ))
                )}
                {/* Auto-scroll anchor */}
                <div ref={messagesEndRef} />
              </div>

              {/* ── Message Composer ── */}
              <div className="composer">
                {sendError && (
                  <div className="composer-error">{sendError}</div>
                )}
                <div className="composer-row">
                  <textarea
                    className="composer-input"
                    placeholder="Type a message…"
                    rows={1}
                    value={messageInput}
                    onChange={(e) => setMessageInput(e.target.value)}
                    onKeyDown={handleKeyDown}
                    disabled={sending}
                  />
                  <button
                    className="composer-btn"
                    onClick={sendMessage}
                    disabled={sending || !messageInput.trim()}
                  >
                    {sending ? "…" : "Send"}
                  </button>
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
