"use client";

import { useState, useEffect, useCallback, useRef } from "react";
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
  return new Date(dateStr).toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit" });
}

/* ─── Main Page ───────────────────────────────── */

export default function PaxPage() {
  /* ── Events for dropdown ── */
  const [events, setEvents] = useState([]);
  const [eventsLoading, setEventsLoading] = useState(true);

  /* ── Create Session ── */
  const [createPnr, setCreatePnr] = useState("");
  const [createFirstName, setCreateFirstName] = useState("");
  const [createLastName, setCreateLastName] = useState("");
  const [createPhone, setCreatePhone] = useState("");
  const [createEventId, setCreateEventId] = useState("");
  const [createResult, setCreateResult] = useState(null);
  const [createError, setCreateError] = useState(null);
  const [creating, setCreating] = useState(false);

  /* ── PAX Login ── */
  const [loginPnr, setLoginPnr] = useState("");
  const [loginFirstName, setLoginFirstName] = useState("");
  const [loginLastName, setLoginLastName] = useState("");
  const [loginEventId, setLoginEventId] = useState("");
  const [loginResult, setLoginResult] = useState(null);
  const [loginError, setLoginError] = useState(null);
  const [loggingIn, setLoggingIn] = useState(false);

  /* ── Check Status ── */
  const [statusSessionId, setStatusSessionId] = useState("");
  const [statusResult, setStatusResult] = useState(null);
  const [statusError, setStatusError] = useState(null);
  const [checkingStatus, setCheckingStatus] = useState(false);

  /* ── Channel Messages Viewer ── */
  const [viewerChannelId, setViewerChannelId] = useState("");
  const [viewerMessages, setViewerMessages] = useState([]);
  const [viewerLoading, setViewerLoading] = useState(false);
  const [viewerError, setViewerError] = useState(null);
  const [messageInput, setMessageInput] = useState("");
  const [sending, setSending] = useState(false);
  const [sendError, setSendError] = useState(null);
  const messagesEndRef = useRef(null);

  /* ── Load events for dropdown ── */
  useEffect(() => {
    api("/events")
      .then((data) => {
        const list = data.events ?? data.results ?? [];
        setEvents(list);
      })
      .catch(() => {})
      .finally(() => setEventsLoading(false));
  }, []);

  /* ── Create Session ── */
  const handleCreateSession = useCallback(async (e) => {
    e.preventDefault();
    setCreateError(null);
    setCreateResult(null);
    if (!createPnr.trim() || !createFirstName.trim() || !createLastName.trim() || !createEventId.trim()) return;
    setCreating(true);
    try {
      const body = {
        pnr: createPnr.trim().toUpperCase(),
        first_name: createFirstName.trim(),
        last_name: createLastName.trim(),
        event_id: createEventId.trim(),
      };
      if (createPhone.trim()) body.phone_number = createPhone.trim();
      const res = await api("/pax/sessions", {
        method: "POST",
        body: JSON.stringify(body),
      });
      setCreateResult(res);
      // Pre-fill status check with the new session ID
      setStatusSessionId(res.session_id);
    } catch (e) {
      setCreateError(typeof e === "object" ? (e.error || e.detail || JSON.stringify(e)) : e);
    }
    setCreating(false);
  }, [createPnr, createFirstName, createLastName, createPhone, createEventId]);

  /* ── PAX Login ── */
  const handleLogin = useCallback(async (e) => {
    e.preventDefault();
    setLoginError(null);
    setLoginResult(null);
    if (!loginPnr.trim() || !loginFirstName.trim() || !loginLastName.trim()) return;
    setLoggingIn(true);
    try {
      const body = {
        pnr: loginPnr.trim().toUpperCase(),
        first_name: loginFirstName.trim(),
        last_name: loginLastName.trim(),
      };
      if (loginEventId.trim()) body.event_id = loginEventId.trim();
      const res = await api("/pax/login", {
        method: "POST",
        body: JSON.stringify(body),
      });
      setLoginResult(res);
      setStatusSessionId(res.session_id);
    } catch (e) {
      setLoginError(typeof e === "object" ? (e.error || e.detail || JSON.stringify(e)) : e);
    }
    setLoggingIn(false);
  }, [loginPnr, loginFirstName, loginLastName, loginEventId]);

  /* ── Check Status ── */
  const handleCheckStatus = useCallback(async (e) => {
    e.preventDefault();
    setStatusError(null);
    setStatusResult(null);
    if (!statusSessionId.trim()) return;
    setCheckingStatus(true);
    try {
      const res = await api(`/pax/sessions/${statusSessionId.trim()}`);
      setStatusResult(res);
    } catch (e) {
      setStatusError(typeof e === "object" ? (e.error || e.detail || JSON.stringify(e)) : e);
    }
    setCheckingStatus(false);
  }, [statusSessionId]);

  /* ── Load channel messages ── */
  const loadMessages = useCallback(async (channelId) => {
    setViewerLoading(true);
    setViewerError(null);
    try {
      const data = await api(`/messages/${channelId}`);
      setViewerMessages(data.messages ?? []);
    } catch (e) {
      setViewerMessages([]);
      setViewerError(typeof e === "object" ? (e.error || e.detail || "Failed to load messages.") : e);
    }
    setViewerLoading(false);
  }, []);

  /* ── Send message to PAX channel ── */
  const sendPaxMessage = useCallback(async () => {
    const text = messageInput.trim();
    if (!text || !viewerChannelId.trim()) return;
    setSending(true);
    setSendError(null);
    try {
      await api("/messages/send", {
        method: "POST",
        body: JSON.stringify({
          channel_id: viewerChannelId.trim(),
          message: text,
          event_id: statusResult?.event_id || viewerChannelId.trim(),
        }),
      });
      setMessageInput("");
      loadMessages(viewerChannelId.trim());
    } catch (e) {
      setSendError(typeof e === "object" ? (e.error || e.detail || "Failed to send.") : e);
    }
    setSending(false);
  }, [messageInput, viewerChannelId, statusResult, loadMessages]);

  const handleViewerKeyDown = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendPaxMessage();
    }
  };

  /* Auto-scroll on new messages */
  useEffect(() => {
    if (messagesEndRef.current) {
      messagesEndRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [viewerMessages]);

  const handleLoadChannel = (e) => {
    e.preventDefault();
    if (!viewerChannelId.trim()) return;
    loadMessages(viewerChannelId.trim());
  };

  const autoFillViewer = (channelId) => {
    setViewerChannelId(channelId);
    loadMessages(channelId);
  };

  /* ─── Render ────────────────────────────────── */

  const activeEvents = events.filter((e) => e.status === "ACTIVE");

  const ResultCard = ({ label, data }) =>
    data ? (
      <details className="result-details" open>
        <summary>{label} ✓</summary>
        <pre className="result-pre">{JSON.stringify(data, null, 2)}</pre>
      </details>
    ) : null;

  return (
    <div className="app">
      {/* ── Navigation ─────────────────────────── */}
      <div className="nav-bar">
        <Link href="/" className="nav-link">
          ← Dashboard
        </Link>
        <span className="nav-current">PAX Session Management</span>
      </div>

      <header>
        <h1>🎫 PAX Sessions</h1>
        <p>Create passenger sessions, login, and check status</p>
      </header>

      {/* ── Active Events Quick-Select ──────────── */}
      {!eventsLoading && activeEvents.length > 0 && (
        <div className="card">
          <h2>📌 Active Events</h2>
          <div className="pax-event-chips">
            {activeEvents.map((ev) => (
              <button
                key={ev.id}
                className="event-chip"
                onClick={() => {
                  setCreateEventId(ev.id);
                  setLoginEventId(ev.id);
                }}
                title={`${ev.flight_number} · ${ev.origin}→${ev.destination}`}
              >
                <span className="chip-flight">{ev.flight_number}</span>
                <span className="chip-route">
                  {ev.origin}→{ev.destination}
                </span>
              </button>
            ))}
          </div>
        </div>
      )}

      <div className="pax-grid">
        {/* ── Panel 1: Create Session ───────────── */}
        <div className="card pax-panel">
          <h2>➕ Create Session</h2>
          <form onSubmit={handleCreateSession} className="pax-form">
            <label>
              PNR
              <input
                value={createPnr}
                onChange={(e) => setCreatePnr(e.target.value)}
                placeholder="e.g. QKL7RM"
                required
                className="pax-input"
              />
            </label>
            <div className="pax-row">
              <label>
                First Name
                <input
                  value={createFirstName}
                  onChange={(e) => setCreateFirstName(e.target.value)}
                  placeholder="Jane"
                  required
                  className="pax-input"
                />
              </label>
              <label>
                Last Name
                <input
                  value={createLastName}
                  onChange={(e) => setCreateLastName(e.target.value)}
                  placeholder="Doe"
                  required
                  className="pax-input"
                />
              </label>
            </div>
            <label>
              Phone
              <input
                value={createPhone}
                onChange={(e) => setCreatePhone(e.target.value)}
                placeholder="+1 555-0000 (optional)"
                className="pax-input"
              />
            </label>
            <label>
              Event ID
              <input
                value={createEventId}
                onChange={(e) => setCreateEventId(e.target.value)}
                placeholder="Paste event ID or click an active event above"
                required
                className="pax-input"
              />
            </label>
            <button
              type="submit"
              className="pax-btn"
              disabled={creating || !createPnr.trim() || !createFirstName.trim() || !createLastName.trim() || !createEventId.trim()}
            >
              {creating ? "Creating…" : "Create Session"}
            </button>
          </form>

          {createError && (
            <div className="pax-error">{createError}</div>
          )}
          <ResultCard label="Create result" data={createResult} />
        </div>

        {/* ── Panel 2: PAX Login ────────────────── */}
        <div className="card pax-panel">
          <h2>🔑 PAX Login</h2>
          <form onSubmit={handleLogin} className="pax-form">
            <label>
              PNR
              <input
                value={loginPnr}
                onChange={(e) => setLoginPnr(e.target.value)}
                placeholder="e.g. QKL7RM"
                required
                className="pax-input"
              />
            </label>
            <div className="pax-row">
              <label>
                First Name
                <input
                  value={loginFirstName}
                  onChange={(e) => setLoginFirstName(e.target.value)}
                  placeholder="Jane"
                  required
                  className="pax-input"
                />
              </label>
              <label>
                Last Name
                <input
                  value={loginLastName}
                  onChange={(e) => setLoginLastName(e.target.value)}
                  placeholder="Doe"
                  required
                  className="pax-input"
                />
              </label>
            </div>
            <label>
              Event ID
              <input
                value={loginEventId}
                onChange={(e) => setLoginEventId(e.target.value)}
                placeholder="Leave blank for most recent active event"
                className="pax-input"
              />
            </label>
            <button
              type="submit"
              className="pax-btn"
              disabled={loggingIn || !loginPnr.trim() || !loginFirstName.trim() || !loginLastName.trim()}
            >
              {loggingIn ? "Logging in…" : "Login"}
            </button>
          </form>

          {loginError && (
            <div className="pax-error">{loginError}</div>
          )}
          <ResultCard label="Login result" data={loginResult} />
        </div>

        {/* ── Panel 3: Check Status ─────────────── */}
        <div className="card pax-panel">
          <h2>📋 Check Status</h2>
          <form onSubmit={handleCheckStatus} className="pax-form">
            <label>
              Session ID
              <input
                value={statusSessionId}
                onChange={(e) => setStatusSessionId(e.target.value)}
                placeholder="Paste a session UUID or click an event chip above"
                required
                className="pax-input"
              />
            </label>
            <button
              type="submit"
              className="pax-btn"
              disabled={checkingStatus || !statusSessionId.trim()}
            >
              {checkingStatus ? "Checking…" : "Check Status"}
            </button>
          </form>

          {statusError && (
            <div className="pax-error">{statusError}</div>
          )}

          {statusResult && (
            <div className="status-card">
              <div className="status-header">
                <span
                  className={`status-badge ${(statusResult.status || "").toLowerCase()}`}
                >
                  {statusResult.status}
                </span>
                {statusResult.is_expired && (
                  <span className="status-badge expired">EXPIRED</span>
                )}
              </div>
              <div className="status-grid">
                <div>
                  <div className="meta-label">PNR</div>
                  <div className="meta-value">{statusResult.pnr}</div>
                </div>
                <div>
                  <div className="meta-label">Passenger</div>
                  <div className="meta-value">
                    {statusResult.first_name} {statusResult.last_name}
                  </div>
                </div>
                <div>
                  <div className="meta-label">Flight</div>
                  <div className="meta-value">{statusResult.flight}</div>
                </div>
                <div>
                  <div className="meta-label">Event Status</div>
                  <div className="meta-value">{statusResult.event_status}</div>
                </div>
                <div>
                  <div className="meta-label">Expires</div>
                  <div className="meta-value">{timeAgo(statusResult.expires_at)}</div>
                </div>
                <div>
                  <div className="meta-label">Created</div>
                  <div className="meta-value">{timeAgo(statusResult.created_at)}</div>
                </div>
              </div>
              {statusResult.mattermost_channel_id && (
                <div style={{ fontSize: "0.75rem", color: "var(--text-muted)", marginTop: "0.75rem", display: "flex", alignItems: "center", gap: "0.4rem", flexWrap: "wrap" }}>
                  <span>Channel ID:</span>
                  <code style={{ fontSize: "0.7rem", color: "var(--text)", background: "var(--surface)", padding: "0.15rem 0.4rem", borderRadius: 4, wordBreak: "break-all" }}>
                    {statusResult.mattermost_channel_id}
                  </code>
                  <button
                    onClick={() => autoFillViewer(statusResult.mattermost_channel_id)}
                    style={{
                      border: "1px solid var(--accent)",
                      borderRadius: 6,
                      background: "transparent",
                      color: "var(--accent)",
                      fontSize: "0.7rem",
                      padding: "0.15rem 0.5rem",
                      cursor: "pointer",
                      fontWeight: 500,
                    }}
                  >
                    View Messages
                  </button>
                </div>
              )}
              <details className="result-details" style={{ marginTop: "0.75rem" }}>
                <summary>Full response</summary>
                <pre className="result-pre">{JSON.stringify(statusResult, null, 2)}</pre>
              </details>
            </div>
          )}
        </div>

        {/* ── Panel 4: Channel Messages Viewer ── */}
        <div className="card pax-panel" style={{ gridColumn: "1 / -1" }}>
          <h2>💬 Channel Messages</h2>
          <form onSubmit={handleLoadChannel} className="pax-form">
            <label>
              Channel ID
              <div className="pax-row" style={{ gridTemplateColumns: "1fr auto" }}>
                <input
                  value={viewerChannelId}
                  onChange={(e) => setViewerChannelId(e.target.value)}
                  placeholder={'Paste a Mattermost channel ID (click View Messages in status card)'}
                  required
                  className="pax-input"
                />
                <button
                  type="submit"
                  className="pax-btn"
                  disabled={viewerLoading || !viewerChannelId.trim()}
                  style={{ marginTop: 0 }}
                >
                  {viewerLoading ? "…" : "Load"}
                </button>
              </div>
            </label>
          </form>

          {viewerError && (
            <div className="pax-error">{viewerError}</div>
          )}

          {/* ── Messages List ── */}
          <div style={{ marginTop: "0.75rem", maxHeight: 400, overflowY: "auto", border: "1px solid var(--border)", borderRadius: 8, background: "var(--bg)" }}>
            {viewerLoading ? (
              <div className="loading" style={{ padding: "2rem" }}>Loading messages…</div>
            ) : viewerMessages.length === 0 && !viewerError ? (
              <div className="loading" style={{ padding: "2rem" }}>
                {viewerChannelId ? "No messages in this channel yet." : "Enter a Channel ID above and click Load."}
              </div>
            ) : (
              viewerMessages.map((msg) => (
                <div className="message-item" key={msg.id}>
                  <div className="message-sender">
                    <span className="message-author">{msg.sender?.name || "Unknown"}</span>
                    <span className="message-role">
                      {msg.sender?.role ? msg.sender.role.replace(/_/g, " ").toLowerCase() : ""}
                    </span>
                    <span className="message-time">{formatTime(msg.timestamp)}</span>
                  </div>
                  <div className="message-text">{msg.text}</div>
                </div>
              ))
            )}
            <div ref={messagesEndRef} />
          </div>

          {/* ── Composer ── */}
          {viewerMessages.length > 0 && viewerChannelId && (
            <div className="composer" style={{ marginTop: "0.5rem", borderRadius: 8, padding: "0.5rem" }}>
              {sendError && <div className="composer-error">{sendError}</div>}
              <div className="composer-row">
                <textarea
                  className="composer-input"
                  placeholder="Reply to this channel…"
                  rows={1}
                  value={messageInput}
                  onChange={(e) => setMessageInput(e.target.value)}
                  onKeyDown={handleViewerKeyDown}
                  disabled={sending}
                />
                <button
                  className="composer-btn"
                  onClick={sendPaxMessage}
                  disabled={sending || !messageInput.trim()}
                >
                  {sending ? "…" : "Send"}
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
