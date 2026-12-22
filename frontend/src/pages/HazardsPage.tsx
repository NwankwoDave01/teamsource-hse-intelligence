import React, { useCallback, useEffect, useState } from "react";
import { AlertTriangle, Plus } from "lucide-react";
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
  Hazard,
  HazardCategory,
  HazardStatus,
  ListResponse,
  RiskMatrixResponse,
  RiskRating,
} from "../types/api";

const CATEGORIES: HazardCategory[] = [
  "physical",
  "chemical",
  "biological",
  "ergonomic",
  "psychosocial",
  "electrical",
  "mechanical",
  "fire",
  "environmental",
  "working_at_height",
  "other",
];
const LIKELIHOOD = ["Rare", "Unlikely", "Possible", "Likely", "Almost certain"];
const SEVERITY_SCALE = ["Insignificant", "Minor", "Moderate", "Major", "Catastrophic"];
const RATINGS: RiskRating[] = ["low", "medium", "high", "critical"];
const STATUSES: HazardStatus[] = ["open", "assessed", "mitigating", "controlled", "closed"];

function calcRating(l: number, s: number): RiskRating {
  const score = l * s;
  if (score >= 17) return "critical";
  if (score >= 10) return "high";
  if (score >= 5) return "medium";
  return "low";
}

export function HazardsPage() {
  const { sites, users, isOperational, isOrgWide } = useAuth();
  const { notify } = useToast();
  const [hazards, setHazards] = useState<Hazard[]>([]);
  const [matrix, setMatrix] = useState<RiskMatrixResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [offset, setOffset] = useState(0);
  const [count, setCount] = useState(0);

  const [ratingFilter, setRatingFilter] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [siteFilter, setSiteFilter] = useState("");

  const [createOpen, setCreateOpen] = useState(false);
  const [selected, setSelected] = useState<Hazard | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const [form, setForm] = useState({
    title: "",
    description: "",
    location: "",
    category: "physical" as HazardCategory,
    likelihood: 3,
    severity: 3,
    existing_controls: "",
    recommended_mitigation: "",
    review_date: "",
    site_id: "",
    assigned_to: "",
  });

  const [edit, setEdit] = useState({
    likelihood: 3,
    severity: 3,
    residual_likelihood: "",
    residual_severity: "",
    status: "open" as HazardStatus,
    recommended_mitigation: "",
    review_date: "",
  });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const listQs = buildQuery({
        limit: 50,
        offset,
        risk_rating: ratingFilter || undefined,
        category: categoryFilter || undefined,
        status: statusFilter || undefined,
        site_id: siteFilter || undefined,
      });
      const matrixQs = buildQuery({ site_id: siteFilter || undefined });
      const [hRes, mRes] = await Promise.all([
        apiRequest<ListResponse<Hazard>>(`/api/v1/hazards${listQs}`),
        apiRequest<RiskMatrixResponse>(`/api/v1/hazards/risk-matrix${matrixQs}`),
      ]);
      setHazards(hRes.items);
      setCount(hRes.total);
      setMatrix(mRes);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to load hazards", "error");
    } finally {
      setLoading(false);
    }
  }, [ratingFilter, categoryFilter, statusFilter, siteFilter, offset, notify]);

  useEffect(() => {
    load();
  }, [load]);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    try {
      await apiRequest<Hazard>("/api/v1/hazards", {
        method: "POST",
        body: JSON.stringify({
          title: form.title,
          description: form.description,
          location: form.location,
          category: form.category,
          likelihood: Number(form.likelihood),
          severity: Number(form.severity),
          existing_controls: form.existing_controls || null,
          recommended_mitigation: form.recommended_mitigation || null,
          review_date: form.review_date || null,
          site_id: form.site_id || null,
          assigned_to: form.assigned_to || null,
        }),
      });
      notify("Hazard logged and risk score calculated.", "success");
      setCreateOpen(false);
      setForm({
        title: "", description: "", location: "", category: "physical",
        likelihood: 3, severity: 3, existing_controls: "", recommended_mitigation: "",
        review_date: "", site_id: "", assigned_to: "",
      });
      load();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to create hazard", "error");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleUpdate(e: React.FormEvent) {
    e.preventDefault();
    if (!selected) return;
    setSubmitting(true);
    try {
      const updated = await apiRequest<Hazard>(`/api/v1/hazards/${selected.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          likelihood: Number(edit.likelihood),
          severity: Number(edit.severity),
          residual_likelihood: edit.residual_likelihood ? Number(edit.residual_likelihood) : null,
          residual_severity: edit.residual_severity ? Number(edit.residual_severity) : null,
          status: edit.status,
          recommended_mitigation: edit.recommended_mitigation || null,
          review_date: edit.review_date || null,
        }),
      });
      notify("Hazard assessment updated.", "success");
      setSelected(updated);
      load();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to update hazard", "error");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDelete(id: string) {
    try {
      await apiRequest(`/api/v1/hazards/${id}`, { method: "DELETE" });
      notify("Hazard archived.", "info");
      setSelected(null);
      load();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to archive hazard", "error");
    }
  }

  const cellMap = new Map(
    (matrix?.cells || []).map((c) => [`${c.likelihood}-${c.severity}`, c])
  );
  const previewScore = form.likelihood * form.severity;
  const previewRating = calcRating(form.likelihood, form.severity);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Hazards and risk</h1>
          <p className="page-subtitle">
            Score is likelihood multiplied by severity, from 1 to 25.
          </p>
        </div>
        <button className="btn btn-primary" onClick={() => setCreateOpen(true)}>
          <Plus size={16} /> Add hazard
        </button>
      </div>

      <div className="card" style={{ marginBottom: 20 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14, flexWrap: "wrap", gap: 8 }}>
          <div>
            <h3 className="card-title">Risk matrix</h3>
            <p className="card-subtitle" style={{ marginBottom: 0 }}>
              {matrix?.total_hazards ?? 0} open. Select a cell to filter the list by its rating.
            </p>
          </div>
          {ratingFilter && (
            <button className="btn btn-secondary btn-sm" onClick={() => setRatingFilter("")}>
              Clear rating filter ({formatLabel(ratingFilter)})
            </button>
          )}
        </div>
        <div className="table-wrap">
          <div className="matrix-wrap">
            {[5, 4, 3, 2, 1].map((l) => (
              <React.Fragment key={l}>
                <div className="matrix-axis-label row">{l}. {LIKELIHOOD[l - 1]}</div>
                {[1, 2, 3, 4, 5].map((s) => {
                  const cell = cellMap.get(`${l}-${s}`);
                  const rating = cell?.rating || calcRating(l, s);
                  return (
                    <button type="button" key={s} className={`matrix-cell matrix-cell-${rating}`}
                      onClick={() => { setRatingFilter(ratingFilter === rating ? "" : rating); setOffset(0); }}
                      aria-label={`Likelihood ${l}, severity ${s}, ${rating}, ${cell?.count ?? 0} hazards`}>
                      <span className="matrix-count">{cell?.count || ""}</span>
                      <span className="matrix-score">{l * s}</span>
                    </button>
                  );
                })}
              </React.Fragment>
            ))}
            <div className="matrix-axis-label row">Likelihood / severity</div>
            {SEVERITY_SCALE.map((name, i) => <div key={name} className="matrix-axis-label">{i + 1}. {name}</div>)}
          </div>
        </div>
      </div>

      <div className="card">
        <div className="filter-bar">
          <select className="select" value={ratingFilter} onChange={(e) => { setRatingFilter(e.target.value); setOffset(0); }}>
            <option value="">All ratings</option>
            {RATINGS.map((r) => <option key={r} value={r}>{formatLabel(r)}</option>)}
          </select>
          <select className="select" value={categoryFilter} onChange={(e) => { setCategoryFilter(e.target.value); setOffset(0); }}>
            <option value="">All categories</option>
            {CATEGORIES.map((c) => <option key={c} value={c}>{formatLabel(c)}</option>)}
          </select>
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
        ) : hazards.length === 0 ? (
          <EmptyState
            icon={<AlertTriangle size={28} />}
            title="No hazards recorded"
            description="Identify workplace hazards to populate your live 5×5 risk matrix."
          />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Reference</th>
                  <th>Hazard</th>
                  <th>Category</th>
                  <th>Inherent risk</th>
                  <th>Residual risk</th>
                  <th>Status</th>
                  <th>Review date</th>
                </tr>
              </thead>
              <tbody>
                {hazards.map((h) => (
                  <tr
                    key={h.id}
                    tabIndex={0}
                    onKeyDown={(e) => e.key === "Enter" && e.currentTarget.click()}
                    style={{ cursor: "pointer" }}
                    onClick={() => {
                      setSelected(h);
                      setEdit({
                        likelihood: h.likelihood,
                        severity: h.severity,
                        residual_likelihood: h.residual_likelihood?.toString() || "",
                        residual_severity: h.residual_severity?.toString() || "",
                        status: h.status,
                        recommended_mitigation: h.recommended_mitigation || "",
                        review_date: h.review_date || "",
                      });
                    }}
                  >
                    <td className="ref">{recordRef("HAZ", h.id)}</td>
                    <td>
                      <div style={{ fontWeight: 600 }}>{h.title}</div>
                      <div style={{ fontSize: 12, color: "#64748b" }}>{h.location}</div>
                    </td>
                    <td>{formatLabel(h.category)}</td>
                    <td>
                      <SeverityBadge value={h.risk_rating} />{" "}
                      <span style={{ fontSize: 12, color: "#475569" }}>{h.risk_score}/25</span>
                    </td>
                    <td>
                      {h.residual_risk_rating ? (
                        <>
                          <SeverityBadge value={h.residual_risk_rating} />{" "}
                          <span style={{ fontSize: 12, color: "#475569" }}>{h.residual_risk_score}/25</span>
                        </>
                      ) : (
                        <span style={{ color: "#94a3b8" }}>Not assessed</span>
                      )}
                    </td>
                    <td><StatusBadge value={h.status} /></td>
                    <td>{formatDate(h.review_date)}</td>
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
          title="Add a hazard"
          onClose={() => setCreateOpen(false)}
          footer={
            <>
              <button className="btn btn-secondary" onClick={() => setCreateOpen(false)}>Cancel</button>
              <button className="btn btn-primary" form="create-hazard-form" type="submit" disabled={submitting}>
                {submitting ? "Saving..." : "Save hazard"}
              </button>
            </>
          }
        >
          <form id="create-hazard-form" onSubmit={handleCreate} className="form-grid">
            <div className="field form-full">
              <label>Title</label>
              <input className="input" required minLength={3} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
            </div>
            <div className="field">
              <label>Category</label>
              <select className="select" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value as HazardCategory })}>
                {CATEGORIES.map((c) => <option key={c} value={c}>{formatLabel(c)}</option>)}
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
              <label>Likelihood (1–5)</label>
              <input className="input" type="number" min={1} max={5} value={form.likelihood} onChange={(e) => setForm({ ...form, likelihood: Number(e.target.value) })} />
            </div>
            <div className="field">
              <label>Severity (1–5)</label>
              <input className="input" type="number" min={1} max={5} value={form.severity} onChange={(e) => setForm({ ...form, severity: Number(e.target.value) })} />
            </div>
            <div className="form-full alert alert-warning" style={{ marginBottom: 4 }}>
              Risk score: <strong>{previewScore} / 25</strong>&nbsp;
              <SeverityBadge value={previewRating} />
            </div>
            <div className="field">
              <label>Location</label>
              <input className="input" required value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} />
            </div>
            <div className="field">
              <label>Review date</label>
              <input className="input" type="date" value={form.review_date} onChange={(e) => setForm({ ...form, review_date: e.target.value })} />
            </div>
            {users.length > 0 && (
              <div className="field form-full">
                <label>Responsible person</label>
                <select className="select" value={form.assigned_to} onChange={(e) => setForm({ ...form, assigned_to: e.target.value })}>
                  <option value="">Unassigned</option>
                  {users.map((u) => <option key={u.id} value={u.id}>{u.full_name} ({formatLabel(u.role)})</option>)}
                </select>
              </div>
            )}
            <div className="field form-full">
              <label>Description</label>
              <textarea className="textarea" required value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
            </div>
            <div className="field form-full">
              <label>Existing controls</label>
              <textarea className="textarea" value={form.existing_controls} onChange={(e) => setForm({ ...form, existing_controls: e.target.value })} />
            </div>
            <div className="field form-full">
              <label>Recommended mitigation</label>
              <textarea className="textarea" value={form.recommended_mitigation} onChange={(e) => setForm({ ...form, recommended_mitigation: e.target.value })} />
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
                <button className="btn btn-primary" form="update-hazard-form" type="submit" disabled={submitting}>
                  Save assessment
                </button>
              )}
            </>
          }
        >
          <div style={{ display: "flex", gap: 8, marginBottom: 12, flexWrap: "wrap" }}>
            <SeverityBadge value={selected.risk_rating} />
            <StatusBadge value={selected.status} />
            <span className="badge badge-neutral">Score: {selected.risk_score}/25</span>
          </div>
          <p style={{ marginTop: 0, color: "#334155" }}>{selected.description}</p>
          {selected.existing_controls && (
            <p style={{ fontSize: 13 }}><strong>Existing controls:</strong> {selected.existing_controls}</p>
          )}
          {isOperational && (
            <form id="update-hazard-form" onSubmit={handleUpdate} className="form-grid" style={{ marginTop: 14 }}>
              <div className="field">
                <label>Status</label>
                <select className="select" value={edit.status} onChange={(e) => setEdit({ ...edit, status: e.target.value as HazardStatus })}>
                  {STATUSES.map((s) => <option key={s} value={s}>{formatLabel(s)}</option>)}
                </select>
              </div>
              <div className="field">
                <label>Review date</label>
                <input className="input" type="date" value={edit.review_date} onChange={(e) => setEdit({ ...edit, review_date: e.target.value })} />
              </div>
              <div className="field">
                <label>Inherent likelihood (1–5)</label>
                <input className="input" type="number" min={1} max={5} value={edit.likelihood} onChange={(e) => setEdit({ ...edit, likelihood: Number(e.target.value) })} />
              </div>
              <div className="field">
                <label>Inherent severity (1–5)</label>
                <input className="input" type="number" min={1} max={5} value={edit.severity} onChange={(e) => setEdit({ ...edit, severity: Number(e.target.value) })} />
              </div>
              <div className="field">
                <label>Residual likelihood (1–5)</label>
                <input className="input" type="number" min={1} max={5} placeholder="Optional" value={edit.residual_likelihood} onChange={(e) => setEdit({ ...edit, residual_likelihood: e.target.value })} />
              </div>
              <div className="field">
                <label>Residual severity (1–5)</label>
                <input className="input" type="number" min={1} max={5} placeholder="Optional" value={edit.residual_severity} onChange={(e) => setEdit({ ...edit, residual_severity: e.target.value })} />
              </div>
              <div className="field form-full">
                <label>Recommended mitigation</label>
                <textarea className="textarea" value={edit.recommended_mitigation} onChange={(e) => setEdit({ ...edit, recommended_mitigation: e.target.value })} />
              </div>
            </form>
          )}
        </Modal>
      )}
    </div>
  );
}
