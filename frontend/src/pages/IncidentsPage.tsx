import React, { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Activity, Plus } from "lucide-react";
import { apiRequest, buildQuery } from "../lib/api";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import {
  EmptyState,
  formatDateTime,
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
  Incident,
  IncidentSeverity,
  IncidentStatus,
  IncidentType,
  ListResponse,
} from "../types/api";

const INCIDENT_TYPES: IncidentType[] = [
  "injury",
  "near_miss",
  "property_damage",
  "environmental_incident",
  "unsafe_act",
  "unsafe_condition",
  "fire_or_explosion",
  "equipment_failure",
  "other",
];

const SEVERITIES: IncidentSeverity[] = ["low", "medium", "high", "critical"];
const STATUSES: IncidentStatus[] = ["reported", "under_investigation", "resolved", "closed"];

/** Value for a datetime-local input, in the user's own time zone. */
function toLocalInput(date: Date) {
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

export function IncidentsPage() {
  const { sites, isOperational, isOrgWide, hasRole } = useAuth();
  const { notify } = useToast();
  const [items, setItems] = useState<Incident[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [offset, setOffset] = useState(0);
  const [count, setCount] = useState(0);

  const [severityFilter, setSeverityFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [siteFilter, setSiteFilter] = useState("");

  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [searchParams] = useSearchParams();

  const [createOpen, setCreateOpen] = useState(searchParams.get("new") === "1");
  const [selected, setSelected] = useState<Incident | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const [form, setForm] = useState({
    title: "",
    description: "",
    location: "",
    incident_type: "near_miss" as IncidentType,
    severity: "medium" as IncidentSeverity,
    incident_datetime: toLocalInput(new Date()),
    site_id: "",
  });

  const [editStatus, setEditStatus] = useState<IncidentStatus>("reported");
  const [editSeverity, setEditSeverity] = useState<IncidentSeverity>("medium");
  const [details, setDetails] = useState({ title: "", description: "", location: "" });

  const siteName = (id: string | null) =>
    sites.find((s) => s.id === id)?.name || (id ? "Assigned Site" : "Unassigned");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const qs = buildQuery({
        limit: 50,
        offset,
        severity: severityFilter || undefined,
        status: statusFilter || undefined,
        incident_type: typeFilter || undefined,
        site_id: siteFilter || undefined,
        date_from: dateFrom ? new Date(`${dateFrom}T00:00:00`).toISOString() : undefined,
        date_to: dateTo ? new Date(`${dateTo}T23:59:59`).toISOString() : undefined,
      });
      const res = await apiRequest<ListResponse<Incident>>(`/api/v1/incidents${qs}`);
      setItems(res.items);
      setCount(res.total);
      setTotal(res.total);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to load incidents", "error");
    } finally {
      setLoading(false);
    }
  }, [severityFilter, statusFilter, typeFilter, siteFilter, dateFrom, dateTo, offset, notify]);

  useEffect(() => {
    load();
  }, [load]);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    try {
      await apiRequest<Incident>("/api/v1/incidents", {
        method: "POST",
        body: JSON.stringify({
          title: form.title,
          description: form.description,
          location: form.location,
          incident_type: form.incident_type,
          severity: form.severity,
          incident_datetime: new Date(form.incident_datetime).toISOString(),
          site_id: form.site_id || null,
        }),
      });
      notify("Incident reported with status 'Reported'.", "success");
      setCreateOpen(false);
      setForm({
        title: "",
        description: "",
        location: "",
        incident_type: "near_miss",
        severity: "medium",
        incident_datetime: toLocalInput(new Date()),
        site_id: "",
      });
      load();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to report incident", "error");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleUpdate(e: React.FormEvent) {
    e.preventDefault();
    if (!selected) return;
    setSubmitting(true);
    try {
      const updated = await apiRequest<Incident>(`/api/v1/incidents/${selected.id}`, {
        method: "PATCH",
        // Send only what changed, so role rules apply to real changes.
        body: JSON.stringify({
          ...Object.fromEntries(Object.entries(details).filter(([k, v]) => v !== selected[k as keyof typeof details])),
          ...(editStatus !== selected.status && { status: editStatus }),
          ...(editSeverity !== selected.severity && { severity: editSeverity }),
        }),
      });
      notify("Incident updated.", "success");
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
      await apiRequest(`/api/v1/incidents/${id}`, { method: "DELETE" });
      notify("Incident archived.", "info");
      setSelected(null);
      load();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Archive failed", "error");
    }
  }

  const canClose = hasRole("teamsource_admin", "org_admin", "hse_manager", "hse_officer");

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Incidents and near misses</h1>
          <p className="page-subtitle">
            {total} {total === 1 ? "record" : "records"}. Select one to view or update it.
          </p>
        </div>
        <button className="btn btn-primary" onClick={() => setCreateOpen(true)}>
          <Plus size={16} /> Report incident
        </button>
      </div>

      <div className="card">
        <div className="filter-bar">
          <select className="select" value={severityFilter} onChange={(e) => { setSeverityFilter(e.target.value); setOffset(0); }}>
            <option value="">All severities</option>
            {SEVERITIES.map((s) => <option key={s} value={s}>{formatLabel(s)}</option>)}
          </select>
          <select className="select" value={statusFilter} onChange={(e) => { setStatusFilter(e.target.value); setOffset(0); }}>
            <option value="">All statuses</option>
            {STATUSES.map((s) => <option key={s} value={s}>{formatLabel(s)}</option>)}
          </select>
          <select className="select" value={typeFilter} onChange={(e) => { setTypeFilter(e.target.value); setOffset(0); }}>
            <option value="">All types</option>
            {INCIDENT_TYPES.map((t) => <option key={t} value={t}>{formatLabel(t)}</option>)}
          </select>
          <select className="select" value={siteFilter} onChange={(e) => { setSiteFilter(e.target.value); setOffset(0); }}>
            <option value="">All sites</option>
            {sites.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
          <input className="input" type="date" aria-label="Occurred from" title="Occurred from" value={dateFrom} max={dateTo || undefined} onChange={(e) => { setDateFrom(e.target.value); setOffset(0); }} />
          <input className="input" type="date" aria-label="Occurred to" title="Occurred to" value={dateTo} min={dateFrom || undefined} onChange={(e) => { setDateTo(e.target.value); setOffset(0); }} />
        </div>

        {loading ? (
          <LoadingState />
        ) : items.length === 0 ? (
          <EmptyState
            icon={<Activity size={28} />}
            title="No incidents found"
            description="No incidents match the current filters. Report one to start tracking."
            action={<button className="btn btn-primary" onClick={() => setCreateOpen(true)}>Report incident</button>}
          />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Reference</th>
                  <th>Title</th>
                  <th>Type</th>
                  <th>Severity</th>
                  <th>Status</th>
                  <th>Site and location</th>
                  <th>Occurred</th>
                </tr>
              </thead>
              <tbody>
                {items.map((inc) => (
                  <tr
                    key={inc.id}
                    tabIndex={0}
                    onKeyDown={(e) => e.key === "Enter" && e.currentTarget.click()}
                    style={{ cursor: "pointer" }}
                    onClick={() => {
                      setSelected(inc);
                      setEditStatus(inc.status);
                      setEditSeverity(inc.severity);
                      setDetails({ title: inc.title, description: inc.description, location: inc.location });
                    }}
                  >
                    <td className="ref">{recordRef("INC", inc.id)}</td>
                    <td style={{ fontWeight: 600 }}>{inc.title}</td>
                    <td>{formatLabel(inc.incident_type)}</td>
                    <td><SeverityBadge value={inc.severity} /></td>
                    <td><StatusBadge value={inc.status} /></td>
                    <td>
                      <div style={{ fontWeight: 500 }}>{siteName(inc.site_id)}</div>
                      <div style={{ fontSize: 12, color: "#64748b" }}>{inc.location}</div>
                    </td>
                    <td style={{ whiteSpace: "nowrap", color: "#475569" }}>
                      {formatDateTime(inc.incident_datetime)}
                    </td>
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
          title="Report an incident"
          onClose={() => setCreateOpen(false)}
          footer={
            <>
              <button className="btn btn-secondary" onClick={() => setCreateOpen(false)}>Cancel</button>
              <button className="btn btn-primary" form="create-incident-form" type="submit" disabled={submitting}>
                {submitting ? "Submitting..." : "Submit report"}
              </button>
            </>
          }
        >
          <p className="card-subtitle">New reports start as Reported. An HSE officer moves them forward.</p>
          <form id="create-incident-form" onSubmit={handleCreate} className="form-grid">
            <div className="field form-full">
              <label>Title</label>
              <input className="input" required minLength={3} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="Concise summary of the incident" />
            </div>
            <div className="field">
              <label>Incident type</label>
              <select className="select" value={form.incident_type} onChange={(e) => setForm({ ...form, incident_type: e.target.value as IncidentType })}>
                {INCIDENT_TYPES.map((t) => <option key={t} value={t}>{formatLabel(t)}</option>)}
              </select>
            </div>
            <div className="field">
              <label>Severity</label>
              <select className="select" value={form.severity} onChange={(e) => setForm({ ...form, severity: e.target.value as IncidentSeverity })}>
                {SEVERITIES.map((s) => <option key={s} value={s}>{formatLabel(s)}</option>)}
              </select>
            </div>
            <div className="field">
              <label>Site</label>
              <select className="select" value={form.site_id} onChange={(e) => setForm({ ...form, site_id: e.target.value })}>
                <option value="">No site</option>
                {sites.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </div>
            <div className="field">
              <label>Date and time</label>
              <input className="input" type="datetime-local" required value={form.incident_datetime} onChange={(e) => setForm({ ...form, incident_datetime: e.target.value })} />
            </div>
            <div className="field form-full">
              <label>Location</label>
              <input className="input" required minLength={2} value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} placeholder="e.g. Loading Dock B" />
            </div>
            <div className="field form-full">
              <label>Description</label>
              <textarea className="textarea" required minLength={5} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} placeholder="Describe what happened, immediate actions taken, and any witnesses..." />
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
              {isOperational && (
                <button className="btn btn-primary" form="update-incident-form" type="submit" disabled={submitting}>
                  Save changes
                </button>
              )}
            </>
          }
        >
          <div style={{ display: "flex", gap: 8, marginBottom: 14, flexWrap: "wrap" }}>
            <SeverityBadge value={selected.severity} />
            <StatusBadge value={selected.status} />
            <span className="badge badge-neutral">{formatLabel(selected.incident_type)}</span>
          </div>
          {!isOperational && <p style={{ marginTop: 0 }}>{selected.description}</p>}
          <dl className="detail">
            <dt>Reference</dt><dd>{recordRef("INC", selected.id)}</dd>
            <dt>Site</dt><dd>{siteName(selected.site_id)}</dd>
            <dt>Location</dt><dd>{selected.location}</dd>
            <dt>Occurred</dt><dd>{formatDateTime(selected.incident_datetime)}</dd>
            <dt>Reported</dt><dd>{formatDateTime(selected.created_at)}</dd>
          </dl>
          {isOperational && (
            <form id="update-incident-form" onSubmit={handleUpdate} className="form-grid">
              <div className="field form-full">
                <label>Title</label>
                <input className="input" required minLength={3} value={details.title} onChange={(e) => setDetails({ ...details, title: e.target.value })} />
              </div>
              <div className="field form-full">
                <label>Location</label>
                <input className="input" required minLength={2} value={details.location} onChange={(e) => setDetails({ ...details, location: e.target.value })} />
              </div>
              <div className="field form-full">
                <label>Description</label>
                <textarea className="textarea" required minLength={5} value={details.description} onChange={(e) => setDetails({ ...details, description: e.target.value })} />
              </div>
              <div className="field">
                <label>Status</label>
                <select className="select" value={editStatus} onChange={(e) => setEditStatus(e.target.value as IncidentStatus)}>
                  {STATUSES.map((s) => (
                    <option
                      key={s}
                      value={s}
                      disabled={!canClose && (s === "resolved" || s === "closed")}
                    >
                      {formatLabel(s)}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label>Severity</label>
                <select className="select" value={editSeverity} onChange={(e) => setEditSeverity(e.target.value as IncidentSeverity)}>
                  {SEVERITIES.map((s) => <option key={s} value={s}>{formatLabel(s)}</option>)}
                </select>
              </div>
            </form>
          )}
        </Modal>
      )}
    </div>
  );
}
