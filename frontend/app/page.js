"use client";

import { useState, useEffect, useCallback } from "react";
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

/* ─── Main App ────────────────────────────────── */

export default function Page() {
  const [events, setEvents] = useState([]);
  const [channels, setChannels] = useState([]);
  const [staff, setStaff] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [showChannels, setShowChannels] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [ev, ch, st] = await Promise.all([
        api("/events").catch(() => { throw "events"; }),
        api("/channels").catch(() => { throw "channels"; }),
        api("/staff/list").catch(() => { throw "staff"; }),
      ]);
      setEvents(Array.isArray(ev) ? ev : ev.results ?? []);
      setChannels(Array.isArray(ch) ? ch : ch.results ?? []);
      setStaff(st.results ?? []);
    } catch (source) {
      setError(`Could not load ${source} — is the backend running on :8000?`);
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    loadData();
    const interval = setInterval(loadData, 15_000);
    return () => clearInterval(interval);
  }, [loadData]);

  const activeEvents = events.filter((e) => e.status === "ACTIVE");
  const resolvedEvents = events.filter((e) => e.status === "RESOLVED");

  /* ─── Render ────────────────────────────────── */

  return (
    <div className="app">
      <header>
        <h1>✈️ Rezolv</h1>
        <p>IRROPS management dashboard</p>
      </header>

      {/* ── Error ──────────────────────────────── */}
      {error && <div className="card" style={{ borderColor: "var(--red)", color: "var(--red)", fontSize: "0.85rem" }}>{error}</div>}

      {/* ── Stats ──────────────────────────────── */}
      <div className="stat-grid">
        <div className="stat">
          <div className="number" style={{ color: "var(--green)" }}>
            {activeEvents.length}
          </div>
          <div className="label">Active Events</div>
        </div>
        <div className="stat">
          <div className="number" style={{ color: "var(--yellow)" }}>
            {resolvedEvents.length}
          </div>
          <div className="label">Resolved</div>
        </div>
        <div className="stat">
          <div className="number" style={{ color: "var(--blue)" }}>
            {channels.length}
          </div>
          <div className="label">Channels</div>
        </div>
        <div className="stat">
          <div className="number" style={{ color: "var(--text)" }}>
            {staff.length}
          </div>
          <div className="label">Staff</div>
        </div>
      </div>

      {/* ── Events ─────────────────────────────── */}
      <div className="card">
        <h2>
          📋 Events
          <span className="badge">{events.length}</span>
        </h2>

        {loading && events.length === 0 ? (
          <div className="loading">Loading events…</div>
        ) : events.length === 0 ? (
          <div className="loading">No events found.</div>
        ) : (
          events.map((ev) => (
            <Link
              href={`/events/${ev.id}`}
              key={ev.id}
              style={{ textDecoration: "none", color: "inherit" }}
            >
              <div className="event-item" style={{ cursor: "pointer" }}>
                <div className="event-meta">
                  <div className="flight">
                    <span
                      className={`status-dot ${ev.status?.toLowerCase()}`}
                    />
                    {ev.flight_number}
                  </div>
                  <div className="route">
                    {ev.origin} → {ev.destination} · {ev.airline}
                  </div>
                  {ev.cancellation_reason && (
                    <div className="reason">{ev.cancellation_reason}</div>
                  )}
                </div>
                <div>
                  <span className={`event-status ${ev.status?.toLowerCase()}`}>
                    {ev.status}
                  </span>
                  <div style={{ fontSize: "0.7rem", color: "var(--text-muted)", marginTop: 4, textAlign: "right" }}>
                    {timeAgo(ev.created_at)}
                  </div>
                </div>
              </div>
            </Link>
          ))
        )}
      </div>

      {/* ── Channels ───────────────────────────── */}
      <div className="card">
        <h2>
          💬 Channels
          <span
            className="badge"
            onClick={() => setShowChannels(!showChannels)}
            style={{ cursor: "pointer", background: showChannels ? "var(--accent)" : "var(--border)" }}
          >
            {showChannels ? "−" : `${channels.length}`}
          </span>
        </h2>

        {!showChannels ? (
          <div className="loading" style={{ padding: "0.5rem" }}>
            Click the badge to view channels.
          </div>
        ) : channels.length === 0 ? (
          <div className="loading">No channels found.</div>
        ) : (
          channels.map((ch) => (
            <div className="event-item" key={ch.id}>
              <div className="event-meta">
                <div className="flight" style={{ fontSize: "0.85rem" }}>
                  {ch.display_name || ch.name}
                </div>
                <div className="route">
                  {ch.type?.toLowerCase?.() === "direct"
                    ? "Direct message"
                    : ch.ch_type
                      ? ch.ch_type.replace(/_/g, " ").toLowerCase()
                      : "Channel"}
                </div>
              </div>
              <div style={{ fontSize: "0.7rem", color: "var(--text-muted)" }}>
                {ch.member_count ?? ""}
              </div>
            </div>
          ))
        )}
      </div>

      {/* ── Footer ─────────────────────────────── */}
      <footer
        style={{
          textAlign: "center",
          fontSize: "0.75rem",
          color: "var(--text-muted)",
          padding: "2rem 0 0.5rem",
          borderTop: "1px solid var(--border)",
          marginTop: "0.5rem",
        }}
      >
        Rezolv · Auto-refreshes every 15s
      </footer>
    </div>
  );
}
