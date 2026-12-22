import { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { Bell, LogOut, Menu } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { Brand } from "./Brand";
import { formatLabel } from "./Ui";

export function Layout() {
  const { user, organisation, site, unreadCount, logout, isOrgWide } = useAuth();
  const [open, setOpen] = useState(false);
  const links: [string, string][] = [
    ["/", "Overview"], ["/incidents", "Incidents"], ["/hazards", "Hazards"],
    ["/inspections", "Inspections"], ["/capa", "Actions"], ["/reports", "Reports"],
    ...(isOrgWide ? ([["/admin", "Administration"]] as [string, string][]) : []),
  ];

  return (
    <>
      <header className="topnav">
        <div className="topnav-inner">
          <button className="icon-btn menu-toggle" aria-label="Menu" aria-expanded={open} onClick={() => setOpen(!open)}>
            <Menu size={20} />
          </button>
          <Brand />
          <nav className={`navlinks ${open ? "open" : ""}`}>
            {links.map(([to, label]) => (
              <NavLink key={to} to={to} end={to === "/"} className="nav-link" onClick={() => setOpen(false)}>
                {label}
              </NavLink>
            ))}
          </nav>
          <div className="nav-tools">
            <NavLink to="/notifications" className="icon-btn" aria-label={`Notifications, ${unreadCount} unread`}>
              <Bell size={19} strokeWidth={1.75} />
              {unreadCount > 0 && <span className="nav-badge">{unreadCount > 99 ? "99+" : unreadCount}</span>}
            </NavLink>
            <button className="icon-btn" onClick={logout} aria-label="Sign out" title="Sign out">
              <LogOut size={18} strokeWidth={1.75} />
            </button>
          </div>
        </div>
      </header>
      <div className="contextbar">
        <div>
          <span><strong>{organisation?.name}</strong>, {site ? `${site.name} only` : "all sites"}</span>
          <span>Signed in as <strong>{user?.full_name}</strong> ({formatLabel(user?.role)})</span>
        </div>
      </div>
      <main className="page-content">
        <Outlet />
      </main>
    </>
  );
}
