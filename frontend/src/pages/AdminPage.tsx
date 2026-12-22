import React, { useState } from "react";
import { Building2, MapPin, Plus, Users } from "lucide-react";
import { apiRequest } from "../lib/api";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { formatLabel, Modal } from "../components/Ui";
import type { User, UserRole } from "../types/api";

const ASSIGNABLE_ROLES: UserRole[] = [
  "org_admin",
  "hse_manager",
  "hse_officer",
  "supervisor",
  "employee",
];

export function AdminPage() {
  const { user, organisation, sites, users, isAdmin, refreshContext } = useAuth();
  const { notify } = useToast();

  const [siteModal, setSiteModal] = useState(false);
  const [userModal, setUserModal] = useState(false);
  const [siteForm, setSiteForm] = useState({ name: "", location: "" });
  const [userForm, setUserForm] = useState({
    full_name: "",
    email: "",
    password: "",
    role: "employee" as UserRole,
    site_id: "",
  });
  const [submitting, setSubmitting] = useState(false);

  async function handleCreateSite(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    try {
      await apiRequest("/api/v1/sites", {
        method: "POST",
        body: JSON.stringify({
          name: siteForm.name,
          location: siteForm.location || null,
        }),
      });
      notify("Site created.", "success");
      setSiteModal(false);
      setSiteForm({ name: "", location: "" });
      await refreshContext();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to create site", "error");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleCreateUser(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    try {
      await apiRequest("/api/v1/users", {
        method: "POST",
        body: JSON.stringify({
          full_name: userForm.full_name,
          email: userForm.email,
          password: userForm.password,
          role: userForm.role,
          site_id: userForm.site_id || null,
        }),
      });
      notify("User account created.", "success");
      setUserModal(false);
      setUserForm({ full_name: "", email: "", password: "", role: "employee", site_id: "" });
      await refreshContext();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to create user", "error");
    } finally {
      setSubmitting(false);
    }
  }

  async function changeAccess(u: User, change: { role?: UserRole; site_id?: string | null }) {
    try {
      await apiRequest(`/api/v1/users/${u.id}`, { method: "PATCH", body: JSON.stringify(change) });
      notify(`Access updated for ${u.full_name}.`, "success");
      await refreshContext();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Update failed", "error");
    }
  }

  async function toggleUserActive(u: User) {
    try {
      await apiRequest(`/api/v1/users/${u.id}`, {
        method: "PATCH",
        body: JSON.stringify({ is_active: !u.is_active }),
      });
      notify(`${u.full_name} ${u.is_active ? "deactivated" : "activated"}.`, "info");
      await refreshContext();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Update failed", "error");
    }
  }

  const siteName = (id: string | null) => sites.find((s) => s.id === id)?.name || "All sites";

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Administration</h1>
          <p className="page-subtitle">
            Sites, people and what each person can see.
          </p>
        </div>
      </div>

      <div className="card" style={{ marginBottom: 18 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <Building2 size={18} color="#1e40af" strokeWidth={1.75} />
          <div>
            <div style={{ fontSize: 15, fontWeight: 700, color: "#0f2350" }}>{organisation?.name}</div>
            <div style={{ fontSize: 12.5, color: "#5a6577" }}>
              Sites: {sites.length}. People: {users.length}.
            </div>
          </div>
        </div>
      </div>

      <div className="grid-2" style={{ gridTemplateColumns: "minmax(0,1fr)" }}>
        <div className="card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14 }}>
            <h3 className="card-title" style={{ display: "flex", alignItems: "center", gap: 8, margin: 0 }}>
              <MapPin size={17} /> Sites
            </h3>
            <button className="btn btn-primary btn-sm" onClick={() => setSiteModal(true)}>
              <Plus size={14} /> Add site
            </button>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Location</th>
                </tr>
              </thead>
              <tbody>
                {sites.map((s) => (
                  <tr key={s.id}>
                    <td style={{ fontWeight: 600 }}>{s.name}</td>
                    <td style={{ color: "#475569" }}>{s.location || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14 }}>
            <h3 className="card-title" style={{ display: "flex", alignItems: "center", gap: 8, margin: 0 }}>
              <Users size={17} /> People
            </h3>
            {isAdmin && (
              <button className="btn btn-primary btn-sm" onClick={() => setUserModal(true)}>
                <Plus size={14} /> Add person
              </button>
            )}
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>User</th>
                  <th>Role</th>
                  <th>Site</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {users.map((u) => (
                  <tr key={u.id}>
                    <td>
                      <div style={{ fontWeight: 600 }}>{u.full_name}</div>
                      <div style={{ fontSize: 12, color: "#64748b" }}>{u.email}</div>
                    </td>
                    <td>
                      {isAdmin && u.id !== user?.id ? (
                        <select className="select" aria-label={`Role for ${u.full_name}`} value={u.role} onChange={(e) => changeAccess(u, { role: e.target.value as UserRole })}>
                          {ASSIGNABLE_ROLES.map((r) => <option key={r} value={r}>{formatLabel(r)}</option>)}
                        </select>
                      ) : formatLabel(u.role)}
                    </td>
                    <td>
                      {isAdmin && u.id !== user?.id ? (
                        <select className="select" aria-label={`Site for ${u.full_name}`} value={u.site_id || ""} onChange={(e) => changeAccess(u, { site_id: e.target.value || null })}>
                          <option value="">All sites</option>
                          {sites.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                        </select>
                      ) : siteName(u.site_id)}
                    </td>
                    <td>
                      {isAdmin ? (
                        <button
                          className={`badge ${u.is_active ? "badge-low" : "badge-critical"}`}
                          style={{ border: "none", cursor: "pointer" }}
                          onClick={() => toggleUserActive(u)}
                        >
                          {u.is_active ? "Active" : "Inactive"}
                        </button>
                      ) : (
                        <span className={`badge ${u.is_active ? "badge-low" : "badge-critical"}`}>
                          {u.is_active ? "Active" : "Inactive"}
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {siteModal && (
        <Modal
          title="Add a site"
          onClose={() => setSiteModal(false)}
          footer={
            <>
              <button className="btn btn-secondary" onClick={() => setSiteModal(false)}>Cancel</button>
              <button className="btn btn-primary" form="site-form" type="submit" disabled={submitting}>Save site</button>
            </>
          }
        >
          <form id="site-form" onSubmit={handleCreateSite} className="form-grid">
            <div className="field form-full">
              <label>Site name</label>
              <input className="input" required value={siteForm.name} onChange={(e) => setSiteForm({ ...siteForm, name: e.target.value })} />
            </div>
            <div className="field form-full">
              <label>Address</label>
              <input className="input" value={siteForm.location} onChange={(e) => setSiteForm({ ...siteForm, location: e.target.value })} />
            </div>
          </form>
        </Modal>
      )}

      {userModal && (
        <Modal
          title="Add a person"
          onClose={() => setUserModal(false)}
          footer={
            <>
              <button className="btn btn-secondary" onClick={() => setUserModal(false)}>Cancel</button>
              <button className="btn btn-primary" form="user-form" type="submit" disabled={submitting}>Create person</button>
            </>
          }
        >
          <form id="user-form" onSubmit={handleCreateUser} className="form-grid">
            <div className="field form-full">
              <label>Full name</label>
              <input className="input" required value={userForm.full_name} onChange={(e) => setUserForm({ ...userForm, full_name: e.target.value })} />
            </div>
            <div className="field">
              <label>Email</label>
              <input className="input" type="email" required value={userForm.email} onChange={(e) => setUserForm({ ...userForm, email: e.target.value })} />
            </div>
            <div className="field">
              <label>Temporary password</label>
              <input className="input" type="password" required minLength={8} value={userForm.password} onChange={(e) => setUserForm({ ...userForm, password: e.target.value })} />
            </div>
            <div className="field">
              <label>Role</label>
              <select className="select" value={userForm.role} onChange={(e) => setUserForm({ ...userForm, role: e.target.value as UserRole })}>
                {ASSIGNABLE_ROLES.map((r) => <option key={r} value={r}>{formatLabel(r)}</option>)}
              </select>
            </div>
            <div className="field">
              <label>Limit to site (optional)</label>
              <select className="select" value={userForm.site_id} onChange={(e) => setUserForm({ ...userForm, site_id: e.target.value })}>
                <option value="">All sites</option>
                {sites.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}
