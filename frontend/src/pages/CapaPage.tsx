import React, { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { ListChecks, Plus } from "lucide-react";
import { apiRequest, buildQuery } from "../lib/api";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import {
  EmptyState,
  formatDate,
  formatLabel,
  LoadingState,
  ConfirmButton,
  Pager,
  recordRef,
  Modal,
  SeverityBadge,
  StatusBadge,
} from "../components/Ui";
import type {
  CapaAction,
  CapaActionType,
  CapaListResponse,
  CapaStatus,
  IncidentSeverity,
} from "../types/api";

const STATUS_TABS: Array<{ key: string; label: string }> = [
  { key: "", label: "All" },
  { key: "open", label: "Open" },
  { key: "in_progress", label: "In progress" },
  { key: "pending_verification", label: "Pending verification" },
  { key: "closed", label: "Closed" },
];

export function CapaPage() {
  const { user, sites, users, isOperational, isOrgWide, hasRole } = useAuth();
  const { notify } = useToast();
  const [searchParams] = useSearchParams();
  const [items, setItems] = useState<CapaAction[]>([]);
  const [overdueCount, setOverdueCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [offset, setOffset] = useState(0);
  const [count, setCount] = useState(0);

  const [statusFilter, setStatusFilter] = useState("");
  const [overdueOnly, setOverdueOnly] = useState(searchParams.get("overdue") === "true");
  const [createOpen, setCreateOpen] = useState(false);
  const [selected, setSelected] = useState<CapaAction | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const [form, setForm] = useState({
    title: "",
    description: "",
    action_type: "corrective" as CapaActionType,
    priority: "medium" as IncidentSeverity,
    due_date: new Date(Date.now() + 7 * 86400000).toISOString().slice(0, 10),
    site_id: "",
    assigned_to: "",
  });

  const [edit, setEdit] = useState({
    status: "open" as CapaStatus,
    progress_percent: 0,
    closure_notes: "",
    closure_evidence: "",
  });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const qs = buildQuery({
        limit: 50,
        offset,
        status: statusFilter || undefined,
        overdue_only: overdueOnly || undefined,
      });
      const res = await apiRequest<CapaListResponse>(`/api/v1/capa${qs}`);
      setItems(res.items);
      setCount(res.total);
      setOverdueCount(res.overdue_count);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to load CAPA actions", "error");
    } finally {
      setLoading(false);
    }
  }, [statusFilter, overdueOnly, offset, notify]);

  useEffect(() => {
    load();
  }, [load]);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    try {
      await apiRequest<CapaAction>("/api/v1/capa", {
        method: "POST",
        body: JSON.stringify({
          title: form.title,
          description: form.description,
          action_type: form.action_type,
          priority: form.priority,
          due_date: form.due_date,
          site_id: form.site_id || null,
          assigned_to: form.assigned_to || null,
        }),
      });
      notify("CAPA action created.", "success");
      setCreateOpen(false);
      setForm({
        title: "", description: "", action_type: "corrective", priority: "medium",
        due_date: new Date(Date.now() + 7 * 86400000).toISOString().slice(0, 10),
        site_id: "", assigned_to: "",
      });
      load();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to create CAPA", "error");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleUpdate(e: React.FormEvent) {
    e.preventDefault();
    if (!selected) return;
    setSubmitting(true);
    try {
      const updated = await apiRequest<CapaAction>(`/api/v1/capa/${selected.id}`, {
        method: "PATCH",
        // Send only changed fields: an unchanged status must not trip role rules.
        body: JSON.stringify({
          ...(edit.status !== selected.status && { status: edit.status }),
          ...(edit.progress_percent !== selected.progress_percent && { progress_percent: edit.progress_percent }),
          closure_notes: edit.closure_notes || null,
          closure_evidence: edit.closure_evidence || null,
        }),
      });
      notify("CAPA action updated.", "success");
      setSelected(updated);
      load();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Update failed", "error");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDelete(id: string) {
    try {
      await apiRequest(`/api/v1/capa/${id}`, { method: "DELETE" });
      notify("CAPA archived.", "info");
      setSelected(null);
      load();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Delete failed", "error");
    }
  }

  const userName = (id: string | null) =>
    users.find((u) => u.id === id)?.full_name || (id === user?.id ? user?.full_name : id ? "Assigned" : "Unassigned");
  const canVerify = hasRole("teamsource_admin", "org_admin", "hse_manager", "hse_officer");

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Corrective and preventive actions</h1>
          <p className="page-subtitle">
            Each action has an owner and a due date, and is verified before it closes.
          </p>
        </div>
        <div className="header-actions">
          <button
            className={`btn ${overdueOnly ? "btn-danger" : "btn-secondary"}`}
            onClick={() => { setOverdueOnly((v) => !v); setOffset(0); }}
          >
            Overdue only ({overdueCount})
          </button>
          {isOperational && (
            <button className="btn btn-primary" onClick={() => setCreateOpen(true)}>
              <Plus size={16} /> New action
            </button>
          )}
        </div>
      </div>

      <div className="card">
        <div className="tabs">
          {STATUS_TABS.map((t) => (
            <button
              key={t.key}
              className={`tab-btn ${statusFilter === t.key ? "active" : ""}`}
              onClick={() => { setStatusFilter(t.key); setOffset(0); }}
            >
              {t.label}
            </button>
          ))}
        </div>

        {loading ? (
          <LoadingState />
        ) : items.length === 0 ? (
          <EmptyState
            icon={<ListChecks size={28} />}
            title="No CAPA actions found"
            description="Actions created manually or from inspection findings will appear here."
          />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Reference</th>
                  <th>Action</th>
                  <th>Type</th>
                  <th>Priority</th>
                  <th>Owner</th>
                  <th>Due date</th>
                  <th style={{ width: 140 }}>Progress</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {items.map((c) => (
                  <tr
                    key={c.id}
                    tabIndex={0}
                    onKeyDown={(e) => e.key === "Enter" && e.currentTarget.click()}
                    style={{ cursor: "pointer" }}
                    onClick={() => {
                      setSelected(c);
                      setEdit({
                        status: c.status,
                        progress_percent: c.progress_percent,
                        closure_notes: c.closure_notes || "",
                        closure_evidence: c.closure_evidence || "",
                      });
                    }}
                  >
                    <td className="ref">{recordRef("CAPA", c.id)}</td>
                    <td>
                      <div style={{ fontWeight: 600 }}>{c.title}</div>
                      {c.is_overdue && <span className="badge badge-critical" style={{ marginTop: 4 }}>Overdue</span>}
                    </td>
                    <td>{formatLabel(c.action_type)}</td>
                    <td><SeverityBadge value={c.priority} /></td>
                    <td>{userName(c.assigned_to)}</td>
                    <td style={{ color: c.is_overdue ? "#dc2626" : undefined, fontWeight: c.is_overdue ? 600 : 400 }}>
                      {formatDate(c.due_date)}
                    </td>
                    <td>
                      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                        <div className="progress-track">
                          <div className="progress-fill" style={{ width: `${c.progress_percent}%` }} />
                        </div>
                        <span style={{ fontSize: 12, fontWeight: 600, minWidth: 32 }}>{c.progress_percent}%</span>
                      </div>
                    </td>
                    <td><StatusBadge value={c.status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <Pager offset={offset} limit={50} total={count} onChange={setOffset} />
      </div>

      {createOpen && (
        <Modal
          title="Create action"
          onClose={() => setCreateOpen(false)}
          footer={
            <>
              <button className="btn btn-secondary" onClick={() => setCreateOpen(false)}>Cancel</button>
              <button className="btn btn-primary" form="create-capa-form" type="submit" disabled={submitting}>
                Create action
              </button>
            </>
          }
        >
          <form id="create-capa-form" onSubmit={handleCreate} className="form-grid">
            <div className="field form-full">
              <label>Title</label>
              <input className="input" required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
            </div>
            <div className="field">
              <label>Type</label>
              <select className="select" value={form.action_type} onChange={(e) => setForm({ ...form, action_type: e.target.value as CapaActionType })}>
                <option value="corrective">Corrective</option>
                <option value="preventive">Preventive</option>
              </select>
            </div>
            <div className="field">
              <label>Priority</label>
              <select className="select" value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value as IncidentSeverity })}>
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="critical">Critical</option>
              </select>
            </div>
            <div className="field">
              <label>Due date</label>
              <input className="input" type="date" required value={form.due_date} onChange={(e) => setForm({ ...form, due_date: e.target.value })} />
            </div>
            <div className="field">
              <label>Site</label>
              <select className="select" value={form.site_id} onChange={(e) => setForm({ ...form, site_id: e.target.value })}>
                <option value="">No site</option>
                {sites.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </div>
            <div className="field form-full">
              <label>Assign to</label>
              <select className="select" value={form.assigned_to} onChange={(e) => setForm({ ...form, assigned_to: e.target.value })}>
                <option value="">Unassigned</option>
                {users.map((u) => <option key={u.id} value={u.id}>{u.full_name} ({formatLabel(u.role)})</option>)}
              </select>
            </div>
            <div className="field form-full">
              <label>Description</label>
              <textarea className="textarea" required value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
            </div>
          </form>
        </Modal>
      )}

      {selected && (
        <Modal
          title={selected.title}
          onClose={() => setSelected(null)}
          footer={
            <>
              {isOrgWide && (
                <ConfirmButton key={selected.id} onConfirm={() => handleDelete(selected.id)}>Archive</ConfirmButton>
              )}
              <button className="btn btn-secondary" onClick={() => setSelected(null)}>Close</button>
              {(isOperational || selected.assigned_to === user?.id) && (
                <button className="btn btn-primary" form="update-capa-form" type="submit" disabled={submitting}>
                  Save progress
                </button>
              )}
            </>
          }
        >
          <div style={{ display: "flex", gap: 8, marginBottom: 12, flexWrap: "wrap" }}>
            <SeverityBadge value={selected.priority} />
            <StatusBadge value={selected.status} />
            <span className="badge badge-neutral">{formatLabel(selected.action_type)}</span>
            {selected.is_overdue && <span className="badge badge-critical">Overdue</span>}
          </div>
          <p style={{ marginTop: 0, color: "#334155" }}>{selected.description}</p>
          <form id="update-capa-form" onSubmit={handleUpdate} className="form-grid" style={{ marginTop: 14 }}>
            <div className="field">
              <label>Status</label>
              <select className="select" value={edit.status} onChange={(e) => setEdit({ ...edit, status: e.target.value as CapaStatus })}>
                <option value="open">Open</option>
                <option value="in_progress">In progress</option>
                <option value="pending_verification">Pending verification</option>
                <option value="closed" disabled={!canVerify}>Verified and closed</option>
                <option value="cancelled" disabled={!isOperational}>Cancelled</option>
              </select>
            </div>
            <div className="field">
              <label>Progress ({edit.progress_percent}%)</label>
              <input
                type="range"
                min={0}
                max={100}
                step={5}
                value={edit.progress_percent}
                onChange={(e) => setEdit({ ...edit, progress_percent: Number(e.target.value) })}
              />
            </div>
            <div className="field form-full">
              <label>Closure notes</label>
              <textarea className="textarea" value={edit.closure_notes} onChange={(e) => setEdit({ ...edit, closure_notes: e.target.value })} placeholder="Summarize corrective work completed..." />
            </div>
            <div className="field form-full">
              <label>Closure evidence or reference</label>
              <input className="input" value={edit.closure_evidence} onChange={(e) => setEdit({ ...edit, closure_evidence: e.target.value })} placeholder="e.g. Work Order #WO-4419, photo ref, sign-off sheet" />
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}
