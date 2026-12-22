import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiRequest, getToken, onUnauthorized, setToken } from "../lib/api";
import type {
  AuthTokenResponse,
  MeResponse,
  Organisation,
  Site,
  User,
  UserRole,
} from "../types/api";

interface AuthContextValue {
  user: User | null;
  organisation: Organisation | null;
  site: Site | null;
  sites: Site[];
  users: User[];
  unreadCount: number;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (payload: {
    organisation_name: string;
    full_name: string;
    email: string;
    password: string;
  }) => Promise<void>;
  logout: () => void;
  refreshContext: () => Promise<void>;
  refreshUnreadCount: () => Promise<void>;
  hasRole: (...roles: UserRole[]) => boolean;
  isOperational: boolean;
  isOrgWide: boolean;
  isAdmin: boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [organisation, setOrganisation] = useState<Organisation | null>(null);
  const [site, setSite] = useState<Site | null>(null);
  const [sites, setSites] = useState<Site[]>([]);
  const [users, setUsers] = useState<User[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [loading, setLoading] = useState(true);

  const logout = useCallback(() => {
    setToken(null);
    setUser(null);
    setOrganisation(null);
    setSite(null);
    setSites([]);
    setUsers([]);
    setUnreadCount(0);
  }, []);

  const refreshUnreadCount = useCallback(async () => {
    if (!getToken()) return;
    try {
      const res = await apiRequest<{ unread_count: number }>("/api/v1/notifications?limit=1");
      setUnreadCount(res.unread_count);
    } catch {
      // ignore background poll failures
    }
  }, []);

  const loadBootstrap = useCallback(async () => {
    const me = await apiRequest<MeResponse>("/api/v1/auth/me");
    setUser(me.user);
    setOrganisation(me.organisation);
    setSite(me.site);

    const [siteList, notifRes] = await Promise.all([
      apiRequest<Site[]>("/api/v1/sites"),
      apiRequest<{ unread_count: number }>("/api/v1/notifications?limit=1"),
    ]);
    setSites(siteList);
    setUnreadCount(notifRes.unread_count);

    if (me.user.role !== "employee") {
      try {
        const userList = await apiRequest<User[]>("/api/v1/users");
        setUsers(userList);
      } catch {
        setUsers([]);
      }
    } else {
      setUsers([]);
    }
  }, []);

  useEffect(() => {
    onUnauthorized(logout);
    const token = getToken();
    if (!token) {
      setLoading(false);
      return;
    }
    loadBootstrap()
      .catch(() => logout())
      .finally(() => setLoading(false));
  }, [loadBootstrap, logout]);

  const login = useCallback(
    async (email: string, password: string) => {
      const res = await apiRequest<AuthTokenResponse>("/api/v1/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      setToken(res.access_token);
      await loadBootstrap();
    },
    [loadBootstrap]
  );

  const register = useCallback(
    async (payload: {
      organisation_name: string;
      full_name: string;
      email: string;
      password: string;
    }) => {
      const res = await apiRequest<AuthTokenResponse>("/api/v1/auth/register", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      setToken(res.access_token);
      await loadBootstrap();
    },
    [loadBootstrap]
  );

  const hasRole = useCallback(
    (...roles: UserRole[]) => (user ? roles.includes(user.role) : false),
    [user]
  );

  const isOrgWide = hasRole("teamsource_admin", "org_admin", "hse_manager");
  const isAdmin = hasRole("teamsource_admin", "org_admin");
  const isOperational = hasRole(
    "teamsource_admin",
    "org_admin",
    "hse_manager",
    "hse_officer",
    "supervisor"
  );

  return (
    <AuthContext.Provider
      value={{
        user,
        organisation,
        site,
        sites,
        users,
        unreadCount,
        loading,
        login,
        register,
        logout,
        refreshContext: loadBootstrap,
        refreshUnreadCount,
        hasRole,
        isOperational,
        isOrgWide,
        isAdmin,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
