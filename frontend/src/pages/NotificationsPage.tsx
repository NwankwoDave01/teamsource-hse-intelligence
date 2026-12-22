import React, { useCallback, useEffect, useState } from "react";
import { Bell, BellRing, CheckCheck } from "lucide-react";
import { Link } from "react-router-dom";
import { apiRequest, buildQuery } from "../lib/api";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import {
  EmptyState,
  formatDateTime,
  formatLabel,
  LoadingState,
} from "../components/Ui";
import type { Notification, NotificationListResponse } from "../types/api";

function entityLink(entityType: string | null): string | null {
  if (entityType === "incident") return "/incidents";
  if (entityType === "hazard") return "/hazards";
  if (entityType === "inspection") return "/inspections";
  if (entityType === "capa") return "/capa";
  return null;
}

export function NotificationsPage() {
  const { isOperational, refreshUnreadCount } = useAuth();
  const { notify } = useToast();
  const [items, setItems] = useState<Notification[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [loading, setLoading] = useState(true);
  const [scanning, setScanning] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const qs = buildQuery({ unread_only: unreadOnly || undefined, limit: 50 });
      const res = await apiRequest<NotificationListResponse>(`/api/v1/notifications${qs}`);
      setItems(res.items);
      setUnreadCount(res.unread_count);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to load notifications", "error");
    } finally {
      setLoading(false);
    }
  }, [unreadOnly, notify]);

  useEffect(() => {
    load();
  }, [load]);

  async function markRead(id: string) {
    try {
      await apiRequest(`/api/v1/notifications/${id}/read`, { method: "PATCH" });
      load();
      refreshUnreadCount();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to mark read", "error");
    }
  }

  async function markAllRead() {
    try {
      const res = await apiRequest<{ marked_read: number }>("/api/v1/notifications/read-all", {
        method: "POST",
      });
      notify(`Marked ${res.marked_read} notification(s) as read.`, "success");
      load();
      refreshUnreadCount();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Action failed", "error");
    }
  }

  async function generateReminders() {
    setScanning(true);
    try {
      const res = await apiRequest<{
        created_count: number;
        overdue_capa_reminders: number;
        due_soon_capa_reminders: number;
        hazard_review_reminders: number;
      }>("/api/v1/notifications/generate-reminders", { method: "POST" });
      notify(
        `Scan complete: ${res.created_count} new (${res.overdue_capa_reminders} overdue CAPA, ${res.due_soon_capa_reminders} due soon, ${res.hazard_review_reminders} hazard reviews).`,
        "success"
      );
      load();
      refreshUnreadCount();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Reminder scan failed", "error");
    } finally {
      setScanning(false);
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Notifications</h1>
          <p className="page-subtitle">
            {unreadCount} unread.
          </p>
        </div>
        <div className="header-actions">
          <button className="btn btn-secondary" onClick={() => setUnreadOnly((v) => !v)}>
            {unreadOnly ? "Showing unread" : "Show unread only"}
          </button>
          <button className="btn btn-secondary" onClick={markAllRead} disabled={unreadCount === 0}>
            <CheckCheck size={15} /> Mark all read
          </button>
          {isOperational && (
            <button className="btn btn-primary" onClick={generateReminders} disabled={scanning}>
              <BellRing size={15} /> {scanning ? "Scanning..." : "Check for due items"}
            </button>
          )}
        </div>
      </div>

      <div className="card" style={{ padding: 0, overflow: "hidden" }}>
        {loading ? (
          <LoadingState />
        ) : items.length === 0 ? (
          <EmptyState
            icon={<Bell size={28} />}
            title="You're all caught up"
            description={unreadOnly ? "No unread notifications." : "No notifications yet."}
          />
        ) : (
          items.map((n) => {
            const target = entityLink(n.entity_type);
            return (
              <div key={n.id} className={`notif-row ${n.is_read ? "" : "unread"}`}>
                <div style={{ flex: 1 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                    <strong style={{ fontSize: 14 }}>{n.title}</strong>
                    <span
                      className={`badge ${
                        n.severity === "critical"
                          ? "badge-critical"
                          : n.severity === "warning"
                          ? "badge-medium"
                          : "badge-info"
                      }`}
                    >
                      {formatLabel(n.notification_type)}
                    </span>
                    {!n.is_read && <span className="badge badge-teal">Unread</span>}
                  </div>
                  <p style={{ margin: "4px 0 6px", color: "#334155", fontSize: 13 }}>{n.message}</p>
                  <div style={{ fontSize: 12, color: "#64748b" }}>{formatDateTime(n.created_at)}</div>
                </div>
                <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                  {target && (
                    <Link to={target} className="btn btn-secondary btn-sm">
                      Open
                    </Link>
                  )}
                  {!n.is_read && (
                    <button className="btn btn-primary btn-sm" onClick={() => markRead(n.id)}>
                      Mark as read
                    </button>
                  )}
                </div>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}
