import React, { useEffect, useRef, useState } from "react";
import { X } from "lucide-react";

export function formatLabel(value: string | null | undefined): string {
  if (!value) return "Not set";
  const text = value.replace(/_/g, " ").replace(/\bppe\b/g, "PPE").replace(/\bhse\b/g, "HSE").replace(/\borg\b/g, "organisation");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return "Not set";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "Not set";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function SeverityBadge({ value }: { value: string }) {
  const cls =
    value === "critical"
      ? "badge-critical"
      : value === "high"
      ? "badge-high"
      : value === "medium"
      ? "badge-medium"
      : "badge-low";
  return <span className={`badge ${cls}`}>{formatLabel(value)}</span>;
}

export function StatusBadge({ value }: { value: string }) {
  const done = ["closed", "resolved", "completed", "controlled", "cancelled"].includes(value);
  return <span className={`badge badge-state ${done ? "done" : ""}`}>{formatLabel(value)}</span>;
}

/** Short, quotable record reference derived from the record's UUID. */
export function recordRef(prefix: string, id: string) {
  return `${prefix}-${id.slice(0, 6).toUpperCase()}`;
}

/** Two-step button so a record is never archived by a single mis-click. */
export function ConfirmButton({ onConfirm, children }: { onConfirm: () => void; children: React.ReactNode }) {
  const [armed, setArmed] = useState(false);
  return (
    <button type="button" className="btn btn-danger btn-sm" style={{ marginRight: "auto" }}
      onBlur={() => setArmed(false)} onClick={() => (armed ? onConfirm() : setArmed(true))}>
      {armed ? "Confirm archive" : children}
    </button>
  );
}

export function Pager({ offset, limit, total, onChange }: { offset: number; limit: number; total: number; onChange: (o: number) => void }) {
  if (total <= limit) return null;
  return (
    <div className="pager">
      <span>{offset + 1} to {Math.min(offset + limit, total)} of {total}</span>
      <span className="header-actions">
        <button className="btn btn-secondary btn-sm" disabled={offset === 0} onClick={() => onChange(Math.max(0, offset - limit))}>Previous</button>
        <button className="btn btn-secondary btn-sm" disabled={offset + limit >= total} onClick={() => onChange(offset + limit)}>Next</button>
      </span>
    </div>
  );
}

/** Side drawer: keeps the register visible behind the record being worked on. */
export function Modal({ title, onClose, children, footer, large = false }: {
  title: string; onClose: () => void; children: React.ReactNode; footer?: React.ReactNode; large?: boolean;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const close = useRef(onClose);
  close.current = onClose;
  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    ref.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && close.current();
    window.addEventListener("keydown", onKey);
    return () => { window.removeEventListener("keydown", onKey); previous?.focus(); };
  }, []);
  return (
    <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div ref={ref} tabIndex={-1} role="dialog" aria-modal="true" aria-label={title} className={`modal ${large ? "modal-lg" : ""}`}>
        <div className="modal-header">
          <h3>{title}</h3>
          <button className="btn btn-ghost btn-sm" onClick={onClose} aria-label="Close"><X size={18} /></button>
        </div>
        <div className="modal-body">{children}</div>
        {footer && <div className="modal-footer">{footer}</div>}
      </div>
    </div>
  );
}

export function LoadingState({ label = "Loading..." }: { label?: string }) {
  return (
    <div className="empty-state">
      <div className="spinner" />
      <p style={{ marginTop: 12 }}>{label}</p>
    </div>
  );
}

export function EmptyState({
  icon,
  title,
  description,
  action,
}: {
  icon: React.ReactNode;
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="empty-state">
      <div>{icon}</div>
      <h4>{title}</h4>
      <p>{description}</p>
      {action && <div style={{ marginTop: 14 }}>{action}</div>}
    </div>
  );
}
