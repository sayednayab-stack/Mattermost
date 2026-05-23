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
  if (!dateStr) return "never";
  const diff = Date.now() - new Date(dateStr).getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  return `${Math.floor(hrs / 24)}d ago`;
}

const ROLE_LABELS = {
  REZOLV_OPS: "Rezolv Ops",
  AIRLINE_OCC: "Airline OCC",
  HOTEL: "Hotel",
  TRANSPORT: "Transport",
  CREW: "Crew",
  PAX: "Passenger",
};

const STATUS_LABELS = {
  PENDING: "Pending",
  ACTIVE: "Active",
  DEACTIVATED: "Deactivated",
};

const ROLE_COLORS = {
  REZOLV_OPS: "var(--accent)",
  AIRLINE_OCC: "var(--blue)",
  HOTEL: "var(--yellow)",
  TRANSPORT: "var(--green)",
  CREW: "var(--red)",
  PAX: "var(--text-muted)",
};

const STATUS_COLORS = {
  ACTIVE: "var(--green)",
  PENDING: "var(--yellow)",
  DEACTIVATED: "var(--red)",
};

/* ─── Sub-components ──────────────────────────── */

function RoleBadge({ role }) {
  return (
    <span
      className="staff-role-badge"
      style={{ background: `${ROLE_COLORS[role] || "var(--text-muted)"}22`, color: ROLE_COLORS[role] || "var(--text-muted)" }}
    >
      {ROLE_LABELS[role] || role}
    </span>
  );
}

function StatusBadge({ status }) {
  return (
    <span
      className="staff-status-badge"
      style={{
        background: `${STATUS_COLORS[status] || "var(--text-muted)"}18`,
        color: STATUS_COLORS[status] || "var(--text-muted)",
        borderColor: `${STATUS_COLORS[status] || "var(--text-muted)"}40`,
      }}
    >
      {STATUS_LABELS[status] || status}
    </span>
  );
}

function ConfirmModal({ title, message, confirmLabel, onConfirm, onCancel, danger }) {
  return (
    <div className="staff-modal-overlay" onClick={onCancel}>
      <div className="staff-modal" onClick={(e) => e.stopPropagation()}>
        <h3>{title}</h3>
        <p>{message}</p>
        <div className="staff-modal-actions">
          <button className="staff-btn staff-btn-ghost" onClick={onCancel}>
            Cancel
          </button>
          <button
            className="staff-btn"
            style={danger ? { background: "var(--red)" } : {}}
            onClick={onConfirm}
          >
            {confirmLabel || "Confirm"}
          </button>
        </div>
      </div>
    </div>
  );
}

/* ─── Main Page ───────────────────────────────── */

export default function StaffPage() {
  const [tab, setTab] = useState("list");

  /* ── Staff List ── */
  const [staff, setStaff] = useState([]);
  const [staffLoading, setStaffLoading] = useState(true);
  const [staffError, setStaffError] = useState(null);
  const [roleFilter, setRoleFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [searchQuery, setSearchQuery] = useState("");

  /* ── Create Staff ── */
  const [form, setForm] = useState({
    email: "",
    first_name: "",
    last_name: "",
    role: "AIRLINE_OCC",
    company: "",
    password: "",
    provision_mattermost: true,
  });
  const [creating, setCreating] = useState(false);
  const [createResult, setCreateResult] = useState(null);
  const [createError, setCreateError] = useState(null);

  /* ── Edit Staff ── */
  const [editingUser, setEditingUser] = useState(null);
  const [editForm, setEditForm] = useState({});
  const [saving, setSaving] = useState(false);
  const [editError, setEditError] = useState(null);
  const [editSuccess, setEditSuccess] = useState(null);

  /* ── Deactivate / Activate ── */
  const [confirmUser, setConfirmUser] = useState(null);
  const [confirmAction, setConfirmAction] = useState(null); // 'deactivate' | 'activate'

  /* ── Roles & Permissions ── */
  const [rolesData, setRolesData] = useState(null);
  const [rolesLoading, setRolesLoading] = useState(false);
  const [rolesError, setRolesError] = useState(null);

  /* ── Detail View ── */
  const [detailUser, setDetailUser] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);

  /* ── Load Staff List ── */
  const loadStaff = useCallback(async () => {
    setStaffLoading(true);
    setStaffError(null);
    try {
      const params = new URLSearchParams();
      if (roleFilter) params.set("role", roleFilter);
      if (statusFilter) params.set("status", statusFilter);
      const qs = params.toString();
      const data = await api(`/staff/list${qs ? `?${qs}` : ""}`);
      setStaff(data.users ?? []);
    } catch (e) {
      setStaffError(typeof e === "object" ? (e.error || e.detail || "Failed to load staff.") : e);
    }
    setStaffLoading(false);
  }, [roleFilter, statusFilter]);

  useEffect(() => {
    loadStaff();
  }, [loadStaff]);

  /* ── Load Roles ── */
  const loadRoles = useCallback(async () => {
    setRolesLoading(true);
    setRolesError(null);
    try {
      const data = await api("/rbac/roles");
      setRolesData(data);
    } catch (e) {
      setRolesError(typeof e === "object" ? (e.error || e.detail || "Failed to load roles.") : e);
    }
    setRolesLoading(false);
  }, []);

  useEffect(() => {
    if (tab === "roles") loadRoles();
  }, [tab, loadRoles]);

  /* ── Create Staff ── */
  const handleCreate = useCallback(async (e) => {
    e.preventDefault();
    setCreateError(null);
    setCreateResult(null);
    setCreating(true);
    try {
      const res = await api("/staff", {
        method: "POST",
        body: JSON.stringify(form),
      });
      setCreateResult(res);
      // Reset form
      setForm({
        email: "",
        first_name: "",
        last_name: "",
        role: "AIRLINE_OCC",
        company: "",
        password: "",
        provision_mattermost: true,
      });
      // Refresh list
      loadStaff();
    } catch (e) {
      setCreateError(typeof e === "object" ? (e.error || e.detail || JSON.stringify(e)) : e);
    }
    setCreating(false);
  }, [form, loadStaff]);

  /* ── Edit Staff ── */
  const openEdit = useCallback(async (userId) => {
    setEditError(null);
    setEditSuccess(null);
    setDetailLoading(true);
    try {
      const data = await api(`/staff/${userId}`);
      const user = data.user;
      setEditingUser(user);
      setEditForm({
        first_name: user.first_name || "",
        last_name: user.last_name || "",
        company: user.company || "",
        role: user.role || "",
        status: user.status || "",
        password: "",
      });
    } catch (e) {
      setEditError("Failed to load user details.");
    }
    setDetailLoading(false);
  }, []);

  const handleEditChange = (field, value) => {
    setEditForm((prev) => ({ ...prev, [field]: value }));
  };

  const handleSaveEdit = useCallback(async () => {
    if (!editingUser) return;
    setSaving(true);
    setEditError(null);
    setEditSuccess(null);
    try {
      const body = { ...editForm };
      if (!body.password) delete body.password;
      const res = await api(`/staff/${editingUser.id}`, {
        method: "PUT",
        body: JSON.stringify(body),
      });
      setEditSuccess("Staff user updated successfully.");
      // Refresh list
      loadStaff();
      // Update local editing user
      setEditingUser((prev) => ({ ...prev, ...res.user }));
    } catch (e) {
      setEditError(typeof e === "object" ? (e.error || e.detail || "Failed to update.") : e);
    }
    setSaving(false);
  }, [editingUser, editForm, loadStaff]);

  /* ── Deactivate / Activate ── */
  const handleConfirmAction = useCallback(async () => {
    if (!confirmUser || !confirmAction) return;
    const isDeactivate = confirmAction === "deactivate";
    try {
      if (isDeactivate) {
        await api(`/staff/${confirmUser.id}`, { method: "DELETE" });
      } else {
        // Reactivate via PUT
        await api(`/staff/${confirmUser.id}`, {
          method: "PUT",
          body: JSON.stringify({ status: "ACTIVE" }),
        });
      }
      loadStaff();
    } catch (e) {
      console.error(`Failed to ${confirmAction} user:`, e);
    }
    setConfirmUser(null);
    setConfirmAction(null);
  }, [confirmUser, confirmAction, loadStaff]);

  /* ── View Detail ── */
  const viewDetail = useCallback(async (userId) => {
    setDetailLoading(true);
    try {
      const data = await api(`/staff/${userId}`);
      setDetailUser(data.user);
    } catch (e) {
      console.error("Failed to load staff details:", e);
    }
    setDetailLoading(false);
  }, []);

  /* ── Filtered/Searched Staff ── */
  const filteredStaff = staff.filter((u) => {
    if (!searchQuery.trim()) return true;
    const q = searchQuery.toLowerCase();
    return (
      u.full_name?.toLowerCase().includes(q) ||
      u.email?.toLowerCase().includes(q) ||
      u.company?.toLowerCase().includes(q)
    );
  });

  /* ─── Render ────────────────────────────────── */

  const TABS = [
    { key: "list", label: "All Staff", icon: "👥" },
    { key: "create", label: "Create Staff", icon: "➕" },
    { key: "roles", label: "Roles & Permissions", icon: "🔑" },
  ];

  return (
    <div className="app">
      {/* ── Navigation ─────────────────────────── */}
      <div className="nav-bar">
        <Link href="/" className="nav-link">
          ← Dashboard
        </Link>
        <span className="nav-current">Staff Management</span>
      </div>

      <header>
        <h1>👥 Staff Management</h1>
        <p>Manage staff users, roles, and permissions</p>
      </header>

      {/* ── Tabs ────────────────────────────────── */}
      <div className="staff-tabs">
        {TABS.map((t) => (
          <button
            key={t.key}
            className={`staff-tab ${tab === t.key ? "active" : ""}`}
            onClick={() => setTab(t.key)}
          >
            <span>{t.icon}</span>
            <span>{t.label}</span>
          </button>
        ))}
      </div>

      {/* ════════════════ TAB: Staff List ════════════════ */}
      {tab === "list" && (
        <div>
          {/* ── Filters ── */}
          <div className="staff-filters">
            <div className="staff-filter-group">
              <input
                className="staff-search"
                placeholder="Search by name, email, company…"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
              />
            </div>
            <div className="staff-filter-group">
              <label className="staff-filter-label">Role</label>
              <select
                className="staff-select"
                value={roleFilter}
                onChange={(e) => setRoleFilter(e.target.value)}
              >
                <option value="">All Roles</option>
                {Object.entries(ROLE_LABELS).map(([key, label]) => (
                  <option key={key} value={key}>
                    {label}
                  </option>
                ))}
              </select>
            </div>
            <div className="staff-filter-group">
              <label className="staff-filter-label">Status</label>
              <select
                className="staff-select"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
              >
                <option value="">All Status</option>
                {Object.entries(STATUS_LABELS).map(([key, label]) => (
                  <option key={key} value={key}>
                    {label}
                  </option>
                ))}
              </select>
            </div>
            <button className="staff-btn staff-btn-ghost" onClick={loadStaff}>
              ↻ Refresh
            </button>
          </div>

          {/* ── Staff Table ── */}
          <div className="card" style={{ padding: 0, overflow: "hidden" }}>
            {staffLoading && staff.length === 0 ? (
              <div className="loading">Loading staff…</div>
            ) : staffError ? (
              <div className="loading" style={{ color: "var(--red)" }}>
                {staffError}
              </div>
            ) : filteredStaff.length === 0 ? (
              <div className="loading">
                {staff.length === 0
                  ? "No staff users found. Create one to get started."
                  : "No staff match your filters."}
              </div>
            ) : (
              <div className="staff-table-wrapper">
                <table className="staff-table">
                  <thead>
                    <tr>
                      <th>Name</th>
                      <th>Email</th>
                      <th>Role</th>
                      <th>Company</th>
                      <th>Status</th>
                      <th>Last Login</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredStaff.map((u) => (
                      <tr key={u.id}>
                        <td>
                          <div className="staff-name-cell">
                            <div className="staff-avatar">
                              {u.full_name
                                ? u.full_name
                                    .split(" ")
                                    .map((n) => n[0])
                                    .join("")
                                    .toUpperCase()
                                    .slice(0, 2)
                                : "?"}
                            </div>
                            <div>
                              <div className="staff-name">{u.full_name}</div>
                              {u.mattermost_id && (
                                <div className="staff-mm-indicator">⚡ MM</div>
                              )}
                            </div>
                          </div>
                        </td>
                        <td className="staff-email-cell">{u.email}</td>
                        <td>
                          <RoleBadge role={u.role} />
                        </td>
                        <td className="staff-company-cell">{u.company}</td>
                        <td>
                          <StatusBadge status={u.status} />
                        </td>
                        <td className="staff-time-cell">{timeAgo(u.last_login)}</td>
                        <td>
                          <div className="staff-actions">
                            <button
                              className="staff-action-btn"
                              title="View details"
                              onClick={() => viewDetail(u.id)}
                            >
                              👁️
                            </button>
                            <button
                              className="staff-action-btn"
                              title="Edit"
                              onClick={() => openEdit(u.id)}
                            >
                              ✏️
                            </button>
                            {u.status === "ACTIVE" ? (
                              <button
                                className="staff-action-btn"
                                title="Deactivate"
                                onClick={() => {
                                  setConfirmUser(u);
                                  setConfirmAction("deactivate");
                                }}
                              >
                                🚫
                              </button>
                            ) : (
                              <button
                                className="staff-action-btn"
                                title="Activate"
                                onClick={() => {
                                  setConfirmUser(u);
                                  setConfirmAction("activate");
                                }}
                              >
                                ✅
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          <div className="staff-count">
            {filteredStaff.length} of {staff.length} staff users
          </div>
        </div>
      )}

      {/* ════════════════ TAB: Create Staff ════════════════ */}
      {tab === "create" && (
        <div className="card">
          <h2>➕ Create New Staff User</h2>
          <form onSubmit={handleCreate} className="staff-form">
            <div className="staff-form-row">
              <label className="staff-form-label">
                Email
                <input
                  className="staff-input"
                  type="email"
                  value={form.email}
                  onChange={(e) => setForm((p) => ({ ...p, email: e.target.value }))}
                  placeholder="user@airline.com"
                  required
                />
              </label>
              <label className="staff-form-label">
                Role
                <select
                  className="staff-select"
                  value={form.role}
                  onChange={(e) => setForm((p) => ({ ...p, role: e.target.value }))}
                  required
                >
                  {Object.entries(ROLE_LABELS).map(([key, label]) => (
                    <option key={key} value={key}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <div className="staff-form-row">
              <label className="staff-form-label">
                First Name
                <input
                  className="staff-input"
                  value={form.first_name}
                  onChange={(e) => setForm((p) => ({ ...p, first_name: e.target.value }))}
                  placeholder="Jane"
                  required
                />
              </label>
              <label className="staff-form-label">
                Last Name
                <input
                  className="staff-input"
                  value={form.last_name}
                  onChange={(e) => setForm((p) => ({ ...p, last_name: e.target.value }))}
                  placeholder="Doe"
                  required
                />
              </label>
            </div>
            <div className="staff-form-row">
              <label className="staff-form-label">
                Company
                <input
                  className="staff-input"
                  value={form.company}
                  onChange={(e) => setForm((p) => ({ ...p, company: e.target.value }))}
                  placeholder="Airline Name"
                  required
                />
              </label>
              <label className="staff-form-label">
                Password
                <input
                  className="staff-input"
                  type="password"
                  value={form.password}
                  onChange={(e) => setForm((p) => ({ ...p, password: e.target.value }))}
                  placeholder="Min 8 characters"
                  minLength={8}
                  required
                />
              </label>
            </div>
            <label className="staff-form-label staff-checkbox-label">
              <input
                type="checkbox"
                checked={form.provision_mattermost}
                onChange={(e) => setForm((p) => ({ ...p, provision_mattermost: e.target.checked }))}
              />
              <span>Provision Mattermost account</span>
            </label>
            <button
              type="submit"
              className="staff-btn"
              disabled={
                creating ||
                !form.email.trim() ||
                !form.first_name.trim() ||
                !form.last_name.trim() ||
                !form.company.trim() ||
                form.password.length < 8
              }
            >
              {creating ? "Creating…" : "Create Staff User"}
            </button>
          </form>

          {createError && <div className="staff-error">{createError}</div>}

          {createResult && (
            <details className="staff-result-details" open>
              <summary>
                ✅ Staff created successfully —{" "}
                {createResult.user?.full_name || createResult.user?.email}
              </summary>
              <div className="staff-result-summary">
                <div className="staff-result-row">
                  <span>Mattermost:</span>
                  <span className={createResult.mattermost_provisioned ? "text-green" : "text-muted"}>
                    {createResult.mattermost_provisioned ? "✅ Provisioned" : "❌ Failed"}
                  </span>
                </div>
                {createResult.mattermost_error && (
                  <div className="staff-result-row">
                    <span>Error:</span>
                    <span style={{ color: "var(--red)", fontSize: "0.8rem" }}>
                      {createResult.mattermost_error}
                    </span>
                  </div>
                )}
              </div>
              <pre className="staff-result-pre">{JSON.stringify(createResult, null, 2)}</pre>
            </details>
          )}
        </div>
      )}

      {/* ════════════════ TAB: Roles & Permissions ════════════════ */}
      {tab === "roles" && (
        <div>
          {rolesLoading ? (
            <div className="loading">Loading roles…</div>
          ) : rolesError ? (
            <div className="loading" style={{ color: "var(--red)" }}>
              {rolesError}
            </div>
          ) : !rolesData ? (
            <div className="loading">No role data available.</div>
          ) : (
            <div>
              <div className="staff-roles-grid">
                {(rolesData.roles || []).map((r) => (
                  <div className="card staff-role-card" key={r.role}>
                    <div className="staff-role-header">
                      <div
                        className="staff-role-dot"
                        style={{ background: ROLE_COLORS[r.role] || "var(--text-muted)" }}
                      />
                      <div>
                        <div className="staff-role-name">{r.display_name}</div>
                        <div className="staff-role-key">{r.role}</div>
                      </div>
                    </div>

                    <div className="staff-role-section">
                      <div className="staff-role-section-title">Permissions</div>
                      <div className="staff-perm-list">
                        {rolesData.all_permissions.map((perm) => (
                          <div className="staff-perm-item" key={perm}>
                            <span
                              className={`staff-perm-icon ${r.permissions[perm] ? "granted" : "denied"}`}
                            >
                              {r.permissions[perm] ? "✓" : "—"}
                            </span>
                            <span className="staff-perm-name">
                              {perm.replace(/_/g, " ").replace(/^can_/, "")}
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>

                    <div className="staff-role-section">
                      <div className="staff-role-section-title">
                        Channel Access
                        <span className="staff-channel-count">{r.channel_types_count}</span>
                      </div>
                      <div className="staff-channel-list">
                        {r.channel_types.map((ct) => (
                          <span className="staff-channel-chip" key={ct}>
                            {ct.replace(/_/g, " ").toLowerCase()}
                          </span>
                        ))}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* ════════════════ MODAL: Detail View ════════════════ */}
      {detailUser && (
        <div className="staff-modal-overlay" onClick={() => setDetailUser(null)}>
          <div className="staff-modal staff-modal-wide" onClick={(e) => e.stopPropagation()}>
            <div className="staff-modal-header">
              <h3>👤 Staff Details</h3>
              <button className="staff-modal-close" onClick={() => setDetailUser(null)}>
                ✕
              </button>
            </div>
            <div className="staff-detail-grid">
              <div className="staff-detail-field">
                <span className="staff-detail-label">Name</span>
                <span className="staff-detail-value">{detailUser.full_name}</span>
              </div>
              <div className="staff-detail-field">
                <span className="staff-detail-label">Email</span>
                <span className="staff-detail-value">{detailUser.email}</span>
              </div>
              <div className="staff-detail-field">
                <span className="staff-detail-label">Role</span>
                <RoleBadge role={detailUser.role} />
              </div>
              <div className="staff-detail-field">
                <span className="staff-detail-label">Status</span>
                <StatusBadge status={detailUser.status} />
              </div>
              <div className="staff-detail-field">
                <span className="staff-detail-label">Company</span>
                <span className="staff-detail-value">{detailUser.company}</span>
              </div>
              <div className="staff-detail-field">
                <span className="staff-detail-label">Mattermost ID</span>
                <span className="staff-detail-value-mono">
                  {detailUser.mattermost_id || "—"}
                </span>
              </div>
              <div className="staff-detail-field">
                <span className="staff-detail-label">Created</span>
                <span className="staff-detail-value">{timeAgo(detailUser.created_at)}</span>
              </div>
              <div className="staff-detail-field">
                <span className="staff-detail-label">Last Login</span>
                <span className="staff-detail-value">{timeAgo(detailUser.last_login)}</span>
              </div>
              {detailUser.invited_by && (
                <div className="staff-detail-field">
                  <span className="staff-detail-label">Invited By</span>
                  <span className="staff-detail-value">{detailUser.invited_by.email}</span>
                </div>
              )}
              {detailUser.activated_at && (
                <div className="staff-detail-field">
                  <span className="staff-detail-label">Activated</span>
                  <span className="staff-detail-value">{timeAgo(detailUser.activated_at)}</span>
                </div>
              )}
            </div>
            <div className="staff-modal-actions" style={{ marginTop: "1rem" }}>
              <button
                className="staff-btn"
                onClick={() => {
                  const uid = detailUser.id;
                  setDetailUser(null);
                  openEdit(uid);
                }}
              >
                ✏️ Edit User
              </button>
              <button className="staff-btn staff-btn-ghost" onClick={() => setDetailUser(null)}>
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ════════════════ MODAL: Edit Staff ════════════════ */}
      {editingUser && (
        <div className="staff-modal-overlay" onClick={() => setEditingUser(null)}>
          <div className="staff-modal staff-modal-wide" onClick={(e) => e.stopPropagation()}>
            <div className="staff-modal-header">
              <h3>✏️ Edit Staff</h3>
              <button className="staff-modal-close" onClick={() => setEditingUser(null)}>
                ✕
              </button>
            </div>

            <div className="staff-form" style={{ gap: "0.75rem" }}>
              <div className="staff-form-row">
                <label className="staff-form-label">
                  First Name
                  <input
                    className="staff-input"
                    value={editForm.first_name}
                    onChange={(e) => handleEditChange("first_name", e.target.value)}
                  />
                </label>
                <label className="staff-form-label">
                  Last Name
                  <input
                    className="staff-input"
                    value={editForm.last_name}
                    onChange={(e) => handleEditChange("last_name", e.target.value)}
                  />
                </label>
              </div>
              <div className="staff-form-row">
                <label className="staff-form-label">
                  Company
                  <input
                    className="staff-input"
                    value={editForm.company}
                    onChange={(e) => handleEditChange("company", e.target.value)}
                  />
                </label>
                <label className="staff-form-label">
                  Role
                  <select
                    className="staff-select"
                    value={editForm.role}
                    onChange={(e) => handleEditChange("role", e.target.value)}
                  >
                    {Object.entries(ROLE_LABELS).map(([key, label]) => (
                      <option key={key} value={key}>
                        {label}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              <div className="staff-form-row">
                <label className="staff-form-label">
                  Status
                  <select
                    className="staff-select"
                    value={editForm.status}
                    onChange={(e) => handleEditChange("status", e.target.value)}
                  >
                    {Object.entries(STATUS_LABELS).filter(([k]) => k !== "PENDING").map(([key, label]) => (
                      <option key={key} value={key}>
                        {label}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="staff-form-label">
                  New Password
                  <input
                    className="staff-input"
                    type="password"
                    value={editForm.password}
                    onChange={(e) => handleEditChange("password", e.target.value)}
                    placeholder="Leave blank to keep current"
                    minLength={8}
                  />
                </label>
              </div>
            </div>

            {editError && <div className="staff-error">{editError}</div>}
            {editSuccess && <div className="staff-success">{editSuccess}</div>}

            <div className="staff-modal-actions" style={{ marginTop: "1rem" }}>
              <button className="staff-btn" onClick={handleSaveEdit} disabled={saving}>
                {saving ? "Saving…" : "Save Changes"}
              </button>
              <button className="staff-btn staff-btn-ghost" onClick={() => setEditingUser(null)}>
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ════════════════ MODAL: Confirm Deactivate/Activate ════════════════ */}
      {confirmUser && (
        <ConfirmModal
          title={confirmAction === "deactivate" ? "Deactivate Staff User" : "Activate Staff User"}
          message={
            confirmAction === "deactivate"
              ? `Are you sure you want to deactivate ${confirmUser.full_name} (${confirmUser.email})? They will lose access to the system.`
              : `Reactivate ${confirmUser.full_name} (${confirmUser.email})? They will regain access to the system.`
          }
          confirmLabel={confirmAction === "deactivate" ? "Deactivate" : "Activate"}
          danger={confirmAction === "deactivate"}
          onConfirm={handleConfirmAction}
          onCancel={() => {
            setConfirmUser(null);
            setConfirmAction(null);
          }}
        />
      )}

      {/* ── Footer ── */}
      <footer className="staff-footer">
        Staff Management · Auto-refreshes on actions
      </footer>
    </div>
  );
}
