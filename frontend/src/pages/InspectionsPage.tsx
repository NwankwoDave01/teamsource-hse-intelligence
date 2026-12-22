import React, { useCallback, useEffect, useState } from "react";
import { ClipboardCheck, Plus, Wrench } from "lucide-react";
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
  StatusBadge,
} from "../components/Ui";
import type {
  ChecklistResult,
  IncidentSeverity,
  Inspection,
  InspectionItem,
  InspectionStatus,
  InspectionType,
  ListResponse,
} from "../types/api";

const TYPES: InspectionType[] = [
  "routine", "audit", "equipment", "environmental", "fire_safety", "ppe", "compliance", "follow_up", "other",
];
const STATUSES: InspectionStatus[] = ["scheduled", "in_progress", "completed", "cancelled"];

export function InspectionsPage() {
  const { sites, users, isOperational, isOrgWide } = useAuth();
  const { notify } = useToast();
  const [items, setItems] = useState<Inspection[]>([]);
  const [loading, setLoading] = useState(true);
  const [offset, setOffset] = useState(0);
  const [count, setCount] = useState(0);
  const [statusFilter, setStatusFilter] = useState("");
  const [siteFilter, setSiteFilter] = useState("");

  const [createOpen, setCreateOpen] = useState(false);
  const [selected, setSelected] = useState<Inspection | null>(null);
  const [capaTarget, setCapaTarget] = useState<InspectionItem | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const [form, setForm] = useState({
    title: "",
    description: "",
    inspection_type: "routine" as InspectionType,
    scheduled_date: new Date().toISOString().slice(0, 10),
    site_id: "",
    inspector_id: "",
    questions: [""],
  });
  const [newQuestion, setNewQuestion] = useState("");
  const [capaForm, setCapaForm] = useState({
    due_date: new Date(Date.now() + 7 * 86400000).toISOString().slice(0, 10),
    assigned_to: "",
    title: "",
  });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const qs = buildQuery({
        limit: 50,
        offset,
        status: statusFilter || undefined,
        site_id: siteFilter || undefined,
      });
      const res = await apiRequest<ListResponse<Inspection>>(`/api/v1/inspections${qs}`);
      setItems(res.items);
      setCount(res.total);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to load inspections", "error");
    } finally {
      setLoading(false);
    }
  }, [statusFilter, siteFilter, offset, notify]);

  useEffect(() => {
    load();
  }, [load]);

  async function refreshSelected(id: string) {
    const fresh = await apiRequest<Inspection>(`/api/v1/inspections/${id}`);
    setSelected(fresh);
    load();
  }

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    try {
      await apiRequest<Inspection>("/api/v1/inspections", {
        method: "POST",
        body: JSON.stringify({
          title: form.title,
          description: form.description || null,
          inspection_type: form.inspection_type,
          scheduled_date: form.scheduled_date,
          site_id: form.site_id || null,
          inspector_id: form.inspector_id || null,
          items: form.questions
            .map((q) => q.trim())
            .filter(Boolean)
            .map((q, idx) => ({
              question: q,
              category: formatLabel(form.inspection_type),
              order_index: idx,
            })),
        }),
      });
      notify("Inspection scheduled.", "success");
      setCreateOpen(false);
      setForm({
        title: "", description: "", inspection_type: "routine",
        scheduled_date: new Date().toISOString().slice(0, 10),
        site_id: "", inspector_id: "", questions: [""],
      });
      load();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to create inspection", "error");
    } finally {
      setSubmitting(false);
    }
  }

  async function updateItemResult(item: InspectionItem, result: ChecklistResult) {
    if (!selected) return;
    try {
      await apiRequest(`/api/v1/inspections/${selected.id}/items/${item.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          result,
          is_non_conformity: result === "fail",
          severity: result === "fail" ? item.severity || "medium" : item.severity,
        }),
      });
      await refreshSelected(selected.id);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to update checklist item", "error");
    }
  }

  async function updateItemSeverity(item: InspectionItem, severity: IncidentSeverity) {
    if (!selected) return;
    try {
      await apiRequest(`/api/v1/inspections/${selected.id}/items/${item.id}`, {
        method: "PATCH",
        body: JSON.stringify({ severity }),
      });
      await refreshSelected(selected.id);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to update severity", "error");
    }
  }

  async function updateInspectionStatus(status: InspectionStatus) {
    if (!selected) return;
    try {
      await apiRequest(`/api/v1/inspections/${selected.id}`, {
        method: "PATCH",
        body: JSON.stringify({ status }),
      });
      notify(`Inspection marked ${formatLabel(status)}.`, "success");
      await refreshSelected(selected.id);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to update status", "error");
    }
  }

  async function handleAddChecklistItem() {
    if (!selected || newQuestion.trim().length < 3) return;
    try {
      await apiRequest(`/api/v1/inspections/${selected.id}/items`, {
        method: "POST",
        body: JSON.stringify({ question: newQuestion.trim(), category: "Ad-hoc" }),
      });
      setNewQuestion("");
      await refreshSelected(selected.id);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to add item", "error");
    }
  }

  async function handleCreateCapa(e: React.FormEvent) {
    e.preventDefault();
    if (!selected || !capaTarget) return;
    setSubmitting(true);
    try {
      await apiRequest(`/api/v1/inspections/${selected.id}/items/${capaTarget.id}/create-capa`, {
        method: "POST",
        body: JSON.stringify({
          title: capaForm.title || undefined,
          due_date: capaForm.due_date,
          assigned_to: capaForm.assigned_to || null,
        }),
      });
      notify("Linked CAPA action created from finding.", "success");
      setCapaTarget(null);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to create CAPA", "error");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDelete(id: string) {
    try {
      await apiRequest(`/api/v1/inspections/${id}`, { method: "DELETE" });
      notify("Inspection archived.", "info");
      setSelected(null);
      load();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Delete failed", "error");
    }
  }

  const siteName = (id: string | null) => sites.find((s) => s.id === id)?.name || "Unassigned";

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Inspections and audits</h1>
          <p className="page-subtitle">
            Run checklists, record findings and raise actions from anything that fails.
          </p>
        </div>
        {isOperational && (
          <button className="btn btn-primary" onClick={() => setCreateOpen(true)}>
            <Plus size={16} /> Schedule inspection
          </button>
        )}
      </div>

      <div className="card">
        <div className="filter-bar">
          <select className="select" value={statusFilter} onChange={(e) => { setStatusFilter(e.target.value); setOffset(0); }}>
            <option value="">All statuses</option>
            {STATUSES.map((s) => <option key={s} value={s}>{formatLabel(s)}</option>)}
          </select>
          <select className="select" value={siteFilter} onChange={(e) => { setSiteFilter(e.target.value); setOffset(0); }}>
            <option value="">All sites</option>
            {sites.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
        </div>

        {loading ? (
          <LoadingState />
        ) : items.length === 0 ? (
          <EmptyState
            icon={<ClipboardCheck size={28} />}
            title="No inspections scheduled"
            description="Schedule your first digital safety audit with custom checklist questions."
          />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Reference</th>
                  <th>Inspection</th>
                  <th>Type</th>
                  <th>Site</th>
                  <th>Scheduled</th>
                  <th>Score</th>
                  <th>Findings</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {items.map((ins) => {
                  const ncs = ins.items.filter((i) => i.is_non_conformity).length;
                  return (
                    <tr key={ins.id} tabIndex={0} onKeyDown={(e) => e.key === "Enter" && e.currentTarget.click()} onClick={() => setSelected(ins)}>
                      <td className="ref">{recordRef("INS", ins.id)}</td>
                      <td style={{ fontWeight: 600 }}>{ins.title}</td>
                      <td>{formatLabel(ins.inspection_type)}</td>
                      <td>{siteName(ins.site_id)}</td>
                      <td>{formatDate(ins.scheduled_date)}</td>
                      <td style={{ fontWeight: 600 }}>
                        {ins.overall_score !== null ? `${Number(ins.overall_score).toFixed(0)}%` : "—"}
                      </td>
                      <td>
                        <span className={`badge ${ncs > 0 ? "badge-critical" : "badge-low"}`}>{ncs}</span>
                      </td>
                      <td><StatusBadge value={ins.status} /></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        <Pager offset={offset} limit={50} total={count} onChange={setOffset} />
      </div>

      {createOpen && (
        <Modal
          title="Schedule an inspection"
          onClose={() => setCreateOpen(false)}
          large
          footer={
            <>
              <button className="btn btn-secondary" onClick={() => setCreateOpen(false)}>Cancel</button>
              <button className="btn btn-primary" form="create-ins-form" type="submit" disabled={submitting}>
                {submitting ? "Scheduling..." : "Create inspection"}
              </button>
            </>
          }
        >
          <form id="create-ins-form" onSubmit={handleCreate} className="form-grid">
            <div className="field form-full">
              <label>Title</label>
              <input className="input" required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="e.g. Monthly Fire Safety Walkthrough" />
            </div>
            <div className="field">
              <label>Inspection type</label>
              <select
                className="select"
                value={form.inspection_type}
                onChange={(e) =>
                  setForm({ ...form, inspection_type: e.target.value as InspectionType })
                }
              >
                {TYPES.map((t) => <option key={t} value={t}>{formatLabel(t)}</option>)}
              </select>
            </div>
            <div className="field">
              <label>Scheduled date</label>
              <input className="input" type="date" required value={form.scheduled_date} onChange={(e) => setForm({ ...form, scheduled_date: e.target.value })} />
            </div>
            <div className="field">
              <label>Site</label>
              <select className="select" value={form.site_id} onChange={(e) => setForm({ ...form, site_id: e.target.value })}>
                <option value="">No site</option>
                {sites.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </div>
            <div className="field">
              <label>Inspector</label>
              <select className="select" value={form.inspector_id} onChange={(e) => setForm({ ...form, inspector_id: e.target.value })}>
                <option value="">Unassigned</option>
                {users.map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
              </select>
            </div>
            <div className="field form-full">
              <label>Checklist questions ({form.questions.length})</label>
              {form.questions.map((q, idx) => (
                <div key={idx} style={{ display: "flex", gap: 8, marginBottom: 6 }}>
                  <input
                    className="input"
                    value={q}
                    onChange={(e) => {
                      const next = [...form.questions];
                      next[idx] = e.target.value;
                      setForm({ ...form, questions: next });
                    }}
                  />
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => setForm({ ...form, questions: form.questions.filter((_, i) => i !== idx) })}
                  >
                    Remove
                  </button>
                </div>
              ))}
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                style={{ alignSelf: "flex-start" }}
                onClick={() => setForm({ ...form, questions: [...form.questions, ""] })}
              >
                + Add question
              </button>
            </div>
          </form>
        </Modal>
      )}

      {selected && (
        <Modal
          title={selected.title}
          onClose={() => setSelected(null)}
          large
          footer={
            <>
              {isOrgWide && (
                <ConfirmButton key={selected.id} onConfirm={() => handleDelete(selected.id)}>Archive</ConfirmButton>
              )}
              {isOperational && selected.status !== "completed" && (
                <button className="btn btn-primary" onClick={() => updateInspectionStatus("completed")}>
                  Complete inspection
                </button>
              )}
              <button className="btn btn-secondary" onClick={() => setSelected(null)}>Close</button>
            </>
          }
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10, marginBottom: 16 }}>
            <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
              <StatusBadge value={selected.status} />
              <span className="badge badge-info">{formatLabel(selected.inspection_type)}</span>
              <span className="badge badge-teal">
                Score: {selected.overall_score !== null ? `${Number(selected.overall_score).toFixed(1)}%` : "Pending"}
              </span>
            </div>
            <span style={{ fontSize: 12.5, color: "#64748b" }}>
              {siteName(selected.site_id)}, {formatDate(selected.scheduled_date)}
            </span>
          </div>

          {selected.items.map((item) => (
            <div key={item.id} className={`checklist-item ${item.is_non_conformity ? "nc" : ""}`}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12, flexWrap: "wrap" }}>
                <div style={{ flex: 1, minWidth: 220 }}>
                  <div style={{ fontWeight: 600 }}>{item.question}</div>
                  {item.notes && <div style={{ fontSize: 12.5, color: "#475569", marginTop: 4 }}>{item.notes}</div>}
                </div>
                {isOperational ? (
                  <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                    <div className="result-group">
                      <button
                        type="button"
                        className={`result-btn ${item.result === "pass" ? "active-pass" : ""}`}
                        onClick={() => updateItemResult(item, "pass")}
                      >
                        Pass
                      </button>
                      <button
                        type="button"
                        className={`result-btn ${item.result === "fail" ? "active-fail" : ""}`}
                        onClick={() => updateItemResult(item, "fail")}
                      >
                        Fail
                      </button>
                      <button
                        type="button"
                        className={`result-btn ${item.result === "na" ? "active-na" : ""}`}
                        onClick={() => updateItemResult(item, "na")}
                      >
                        N/A
                      </button>
                    </div>
                  </div>
                ) : (
                  <span className="badge badge-neutral">{formatLabel(item.result)}</span>
                )}
              </div>

              {item.is_non_conformity && (
                <div style={{ display: "flex", alignItems: "center", gap: 10, marginTop: 10, flexWrap: "wrap" }}>
                  <span className="badge badge-critical">Non-conformity</span>
                  {isOperational && (
                    <>
                      <select
                        className="select"
                        style={{ width: 130, padding: "4px 8px", fontSize: 12 }}
                        value={item.severity || "medium"}
                        onChange={(e) => updateItemSeverity(item, e.target.value as IncidentSeverity)}
                      >
                        <option value="low">Low</option>
                        <option value="medium">Medium</option>
                        <option value="high">High</option>
                        <option value="critical">Critical</option>
                      </select>
                      <button
                        type="button"
                        className="btn btn-primary btn-sm"
                        onClick={() => {
                          setCapaTarget(item);
                          setCapaForm({
                            title: `Correct finding: ${item.question.slice(0, 120)}`,
                            due_date: new Date(Date.now() + 7 * 86400000).toISOString().slice(0, 10),
                            assigned_to: "",
                          });
                        }}
                      >
                        <Wrench size={13} /> Create CAPA
                      </button>
                    </>
                  )}
                </div>
              )}
            </div>
          ))}

          {isOperational && (
            <div style={{ display: "flex", gap: 8, marginTop: 14 }}>
              <input
                className="input"
                placeholder="Add another checklist question..."
                value={newQuestion}
                onChange={(e) => setNewQuestion(e.target.value)}
              />
              <button type="button" className="btn btn-secondary" onClick={handleAddChecklistItem}>
                Add
              </button>
            </div>
          )}
        </Modal>
      )}

      {capaTarget && (
        <Modal
          title="Create CAPA from Inspection Finding"
          onClose={() => setCapaTarget(null)}
          footer={
            <>
              <button className="btn btn-secondary" onClick={() => setCapaTarget(null)}>Cancel</button>
              <button className="btn btn-primary" form="finding-capa-form" type="submit" disabled={submitting}>
                Create CAPA
              </button>
            </>
          }
        >
          <form id="finding-capa-form" onSubmit={handleCreateCapa} className="form-grid">
            <div className="field form-full">
              <label>Title</label>
              <input className="input" required value={capaForm.title} onChange={(e) => setCapaForm({ ...capaForm, title: e.target.value })} />
            </div>
            <div className="field">
              <label>Due date</label>
              <input className="input" type="date" required value={capaForm.due_date} onChange={(e) => setCapaForm({ ...capaForm, due_date: e.target.value })} />
            </div>
            <div className="field">
              <label>Assign to</label>
              <select className="select" value={capaForm.assigned_to} onChange={(e) => setCapaForm({ ...capaForm, assigned_to: e.target.value })}>
                <option value="">Unassigned</option>
                {users.map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
              </select>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}
