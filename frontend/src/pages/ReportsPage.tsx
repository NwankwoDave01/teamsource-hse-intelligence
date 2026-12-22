import React, { useCallback, useEffect, useState } from "react";
import { Download, Printer } from "lucide-react";
import { apiRequest, buildQuery, downloadCsv } from "../lib/api";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { formatDateTime, formatLabel, LoadingState } from "../components/Ui";
import type { SummaryReportResponse } from "../types/api";

export function ReportsPage() {
  const { sites } = useAuth();
  const { notify } = useToast();
  const [siteFilter, setSiteFilter] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [report, setReport] = useState<SummaryReportResponse | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const qs = buildQuery({
        site_id: siteFilter || undefined,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
      });
      const res = await apiRequest<SummaryReportResponse>(`/api/v1/analytics/reports/summary${qs}`);
      setReport(res);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to load report", "error");
    } finally {
      setLoading(false);
    }
  }, [siteFilter, dateFrom, dateTo, notify]);

  useEffect(() => {
    load();
  }, [load]);

  async function handleExport(module: "incidents" | "hazards" | "inspections" | "capa") {
    try {
      const qs = buildQuery({ module, site_id: siteFilter || undefined });
      await downloadCsv(`/api/v1/analytics/reports/export${qs}`, `hse_${module}_report.csv`);
      notify(`Exported ${module} CSV report.`, "success");
    } catch (err) {
      notify(err instanceof Error ? err.message : "CSV export failed", "error");
    }
  }

  return (
    <div>
      <div className="page-header no-print">
        <div>
          <h1 className="page-title">Reports</h1>
          <p className="page-subtitle">
            Print a summary, or download records as CSV.
          </p>
        </div>
        <button className="btn btn-secondary" onClick={() => window.print()}>
          <Printer size={15} /> Print report
        </button>
      </div>

      <div className="card no-print" style={{ marginBottom: 20 }}>
        <div className="filter-bar" style={{ marginBottom: 14 }}>
          <select className="select" value={siteFilter} onChange={(e) => setSiteFilter(e.target.value)}>
            <option value="">All sites</option>
            {sites.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
          <input className="input" type="date" aria-label="From date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
          <input className="input" type="date" aria-label="To date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
        </div>
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
          {(["incidents", "hazards", "inspections", "capa"] as const).map((m) => (
            <button key={m} className="btn btn-secondary btn-sm" onClick={() => handleExport(m)}>
              <Download size={14} /> {m === "capa" ? "Actions" : formatLabel(m)} CSV
            </button>
          ))}
        </div>
      </div>

      {loading ? (
        <LoadingState label="Generating report..." />
      ) : report ? (
        <div className="card">
          <div style={{ borderBottom: "1px solid #e2e8f0", paddingBottom: 14, marginBottom: 18 }}>
            <h2 style={{ margin: 0 }}>{report.organisation_name} HSE summary</h2>
            <p style={{ margin: "4px 0 0", color: "#64748b", fontSize: 13 }}>
              Generated {formatDateTime(report.generated_at)}
              {report.date_from || report.date_to
                ? `. Range: ${report.date_from || "Start"} to ${report.date_to || "Now"}`
                : ". All recorded dates"}
            </p>
          </div>

          <div className="figures">
            <div className="figure">
              <div className="figure-name">Incidents</div>
              <div className="figure-value">{report.overview.total_incidents}</div>
              <div className="figure-note">{report.overview.open_incidents} open</div>
            </div>
            <div className="figure">
              <div className="figure-name">High-risk hazards</div>
              <div className="figure-value">{report.overview.high_critical_hazards}</div>
              <div className="figure-note">of {report.overview.total_hazards} total</div>
            </div>
            <div className="figure">
              <div className="figure-name">Inspection score</div>
              <div className="figure-value">
                {report.overview.average_inspection_score !== null
                  ? `${report.overview.average_inspection_score}%`
                  : "None"}
              </div>
              <div className="figure-note">{report.overview.non_conformities} non-conformities</div>
            </div>
            <div className="figure">
              <div className="figure-name">Actions closed</div>
              <div className="figure-value">{report.overview.capa_closure_rate}%</div>
              <div className="figure-note">{report.overview.overdue_capas} overdue</div>
            </div>
          </div>

          <h3 className="card-title" style={{ marginTop: 12 }}>Sites</h3>
          <div className="table-wrap" style={{ marginTop: 10 }}>
            <table>
              <thead>
                <tr>
                  <th>Site</th>
                  <th>Incidents (Open)</th>
                  <th>High-Risk Hazards</th>
                  <th>Completed Inspections</th>
                  <th>Overdue CAPAs</th>
                </tr>
              </thead>
              <tbody>
                {report.site_performance.map((row) => (
                  <tr key={row.site_id || row.site_name}>
                    <td style={{ fontWeight: 600 }}>{row.site_name}</td>
                    <td>{row.total_incidents} ({row.open_incidents})</td>
                    <td>{row.high_risk_hazards}</td>
                    <td>{row.completed_inspections}</td>
                    <td>{row.overdue_capas}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}
    </div>
  );
}
