/**
 * Who is logged in. Login sends username + password + the role picked on the slider to
 * POST /auth/login and keeps the returned JWT (8 hours) in localStorage, so a refresh keeps
 * you logged in. The backend checks the token and role on every request; the UI only hides
 * what a role can't use, it is not the security boundary.
 */
import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, authStore, LOGGED_OUT_EVENT, unwrap, type StoredAuth, type User, type UserRole } from "@/api/client";
import { useUsers } from "@/api/hooks";

type Session = {
  user: User | null;            // the logged-in user (null = show the login page)
  role: UserRole;
  isOfficer: boolean;
  isStaff: boolean;             // officer or control owner (the compliance workspace)
  users: User[];                // active users, for owner pickers (officer/owner only)
  owners: User[];
  login: (username: string, password: string, role: UserRole) => Promise<User>;
  logout: (message?: string) => void;
  notice: string | null;        // why we were logged out (shown on the login page)
  expiresAt: string | null;     // when the current login ends
};

const Ctx = createContext<Session | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [auth, setAuth] = useState<StoredAuth | null>(() => authStore.get());
  const [notice, setNotice] = useState<string | null>(null);
  const user = auth?.user ?? null;
  const isStaff = user?.role === "officer" || user?.role === "owner";
  const users = useUsers(isStaff).data ?? [];

  const logout = useCallback((message?: string) => {
    authStore.clear();
    queryClient.clear();          // never show one user's cached data to the next
    setAuth(null);
    setNotice(message ?? null);
  }, [queryClient]);

  const login = useCallback(async (username: string, password: string, role: UserRole) => {
    const r = await unwrap(api.POST("/auth/login", { body: { username, password, role } }));
    const next = { token: r.access_token, expiresAt: r.expires_at, user: r.user };
    queryClient.clear();
    authStore.set(next);
    setAuth(next);
    setNotice(null);
    return r.user;
  }, [queryClient]);

  // the API rejected the token (expired, deactivated, role changed)
  useEffect(() => {
    const onLoggedOut = (e: Event) => logout((e as CustomEvent<string>).detail);
    window.addEventListener(LOGGED_OUT_EVENT, onLoggedOut);
    return () => window.removeEventListener(LOGGED_OUT_EVENT, onLoggedOut);
  }, [logout]);

  // log out when the token expires, even if the app is idle
  useEffect(() => {
    if (!auth) return;
    const ms = new Date(auth.expiresAt).getTime() - Date.now();
    const t = window.setTimeout(() => logout("Your session has expired - please log in again."), Math.max(0, ms));
    return () => window.clearTimeout(t);
  }, [auth, logout]);

  // on start-up, confirm the saved login is still valid and refresh the profile
  useEffect(() => {
    if (!authStore.get()) return;
    unwrap(api.GET("/auth/me")).then((me) => {
      const saved = authStore.get();
      if (saved) { const next = { ...saved, user: me }; authStore.set(next); setAuth(next); }
    }).catch(() => { /* a 401 already logged us out via LOGGED_OUT_EVENT; other errors: keep the session */ });
  }, []);

  const value = useMemo<Session>(() => ({
    user, role: user?.role ?? "employee", isOfficer: user?.role === "officer", isStaff,
    users, owners: users.filter((u) => u.role === "owner"), login, logout, notice, expiresAt: auth?.expiresAt ?? null,
  }), [user, isStaff, users, login, logout, notice, auth?.expiresAt]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useSession() {
  const s = useContext(Ctx);
  if (!s) throw new Error("useSession outside SessionProvider");
  return s;
}

export const roleLabel: Record<UserRole, string> = {
  officer: "Compliance Officer", owner: "Control Owner", employee: "Employee",
};

/** Where each role lands after logging in. */
export const roleHome: Record<UserRole, string> = { officer: "/", owner: "/actions", employee: "/ask" };
