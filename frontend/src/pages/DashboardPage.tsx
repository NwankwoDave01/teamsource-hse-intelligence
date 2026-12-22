import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiRequest, buildQuery } from "../lib/api";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { formatDate, formatLabel, LoadingState, recordRef, SeverityBadge } from "../components/Ui";
import type { CapaListResponse, CountBucket, DashboardResponse } from "../types/api";

const SEVERITY_ORDER = ["critical", "high", "medium", "low"];
const monthName = (key: string) => new Date(`${key}-15`).toLocaleDateString("en-GB", { month: "short" });

function Breakdown({ title, rows, empty }: { title: string; rows: CountBucket[]; empty: string }) {
  const max = Math.max(1, ...rows.map((r) => r.count));
  return (
    <div className="card">
      <h2 className="card-title" style={{ marginBottom: 10 }}>{title}</h2>
      {rows.length === 0 && <p className="card-subtitle">{empty}</p>}
      {rows.map((r) => (
        <div className="bar-row" key={r.key}>
          <span>{formatLabel(r.key)}</span>
          <span><i style={{ width: `${(r.count / max) * 100}%` }} /></span>
          <b>{r.count}</b>
        </div>
      ))}
    </div>
  );
}

export function DashboardPage() {
  const { sites } = useAuth();
  const { notify } = useToast();
  const [siteId, setSiteId] = useState("");
  const [data, setData] = useState<DashboardResponse | null>(null);
  const [overdue, setOverdue] = useState<CapaListResponse | null>(null);
  const [failed, setFailed] = useState(false);

  const load = useCallback(async () => {
    setFailed(false);
    try {
      const [dash, capa] = await Promise.all([
        apiRequest<DashboardResponse>(`/api/v1/analytics/dashboard${buildQuery({ site_id: siteId })}`),
        apiRequest<CapaListResponse>(`/api/v1/capa${buildQuery({ site_id: siteId, overdue_only: true, limit: 6 })}`),
      ]);
      setData(dash);
      setOverdue(capa);
    } catch (err) {
      setFailed(true);
      notify(err instanceof Error ? err.message : "Could not load the overview", "error");
    }
  }, [siteId, notify]);

  useEffect(() => { load(); }, [load]);

  if (failed && !data) return <button className="btn btn-primary" onClick={load}>Reload overview</button>;
  if (!data) return <LoadingState label="Loading overview" />;
  const o = data.overview;
  const severity = SEVERITY_ORDER.flatMap((k) => data.incidents_by_severity.filter((b) => b.key === k));

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Overview</h1>
          <p className="page-subtitle">What is open, what is late and where.</p>
        </div>
        <div className="header-actions">
          <select className="select" style={{ width: 190 }} aria-label="Site" value={siteId} onChange={(e) => setSiteId(e.target.value)}>
            <option value="">All sites</option>
            {sites.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
          <Link to="/incidents?new=1" className="btn btn-primary">Report incident</Link>
        </div>
      </div>

      <div className="figures">
        <Link to="/incidents" className="figure">
          <div className="figure-name">Open incidents</div>
          <div className="figure-value">{o.open_incidents}</div>
          <div className="figure-note">{o.total_incidents} recorded, {o.critical_high_incidents} high or critical</div>
        </Link>
        <Link to="/capa?overdue=true" className="figure">
          <div className="figure-name">Overdue actions</div>
          <div className="figure-value">{o.overdue_capas}</div>
          <div className={`figure-note ${o.overdue_capas ? "bad" : ""}`}>{o.open_capas} open, {o.capa_closure_rate}% closed</div>
        </Link>
        <Link to="/hazards" className="figure">
          <div className="figure-name">High-risk hazards</div>
          <div className="figure-value">{o.high_critical_hazards}</div>
          <div className="figure-note">of {o.total_hazards} recorded</div>
        </Link>
        <Link to="/inspections" className="figure">
          <div className="figure-name">Inspection score</div>
          <div className="figure-value">{o.average_inspection_score === null ? "Not scored" : `${o.average_inspection_score}%`}</div>
          <div className="figure-note">{o.completed_inspections} of {o.total_inspections} completed, {o.non_conformities} findings</div>
        </Link>
      </div>

      <div className="grid-2 grid-main">
        <div className="card">
          <h2 className="card-title">Overdue actions</h2>
          {!overdue?.items.length ? (
            <p className="card-subtitle">Nothing is overdue.</p>
          ) : (
            <div className="table-wrap">
              <table>
                <thead><tr><th>Reference</th><th>Action</th><th>Priority</th><th>Was due</th></tr></thead>
                <tbody>
                  {overdue.items.map((c) => (
                    <tr key={c.id}>
                      <td className="ref">{recordRef("CAPA", c.id)}</td>
                      <td><Link to="/capa?overdue=true">{c.title}</Link></td>
                      <td><SeverityBadge value={c.priority} /></td>
                      <td style={{ whiteSpace: "nowrap" }}>{formatDate(c.due_date)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
        <Breakdown title="Incidents by severity" rows={severity} empty="No incidents recorded yet." />
      </div>

      <div className="grid-2 grid-main">
        <div className="card">
          <h2 className="card-title">Last six months</h2>
          <div style={{ height: 250 }}>
            <ResponsiveContainer>
              <BarChart data={data.monthly_trend.map((m) => ({ ...m, month: monthName(m.month) }))} barGap={2}>
                <CartesianGrid vertical={false} stroke="#e8ebf1" />
                <XAxis dataKey="month" fontSize={12.5} tickLine={false} stroke="#bcc3d3" />
                <YAxis allowDecimals={false} fontSize={12.5} width={28} axisLine={false} tickLine={false} />
                <Tooltip cursor={{ fill: "#f1f4fd" }} />
                <Legend iconType="square" />
                <Bar isAnimationActive={false} dataKey="incidents" name="Incidents" fill="#0b1d5c" />
                <Bar isAnimationActive={false} dataKey="hazards" name="Hazards" fill="#4868c9" />
                <Bar isAnimationActive={false} dataKey="inspections" name="Inspections" fill="#b4c1ec" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
        <Breakdown title="Actions by status" rows={data.capas_by_status} empty="No actions recorded yet." />
      </div>

      <div className="card">
        <h2 className="card-title" style={{ marginBottom: 10 }}>Sites</h2>
        {data.site_performance.length === 0 ? (
          <p className="card-subtitle">No sites yet. An administrator can add them under Administration.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Site</th><th>Incidents</th><th>Open</th><th>High-risk hazards</th><th>Inspections done</th><th>Overdue actions</th></tr></thead>
              <tbody>
                {data.site_performance.map((r) => (
                  <tr key={r.site_id || r.site_name}>
                    <td><strong>{r.site_name}</strong></td><td>{r.total_incidents}</td><td>{r.open_incidents}</td>
                    <td>{r.high_risk_hazards}</td><td>{r.completed_inspections}</td>
                    <td style={r.overdue_capas ? { color: "var(--danger)", fontWeight: 700 } : undefined}>{r.overdue_capas}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
