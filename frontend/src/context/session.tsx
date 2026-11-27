/**
 * Who is using the app (demo role switcher - there is no login). The backend enforces the
 * same rules (only officers review, only owners/officers move actions), so the UI only
 * hides what a role can't use; it is not the security boundary.
 */
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import type { User, UserRole } from "@/api/client";
import { useUsers } from "@/api/hooks";

type Session = {
  role: UserRole;
  setRole: (r: UserRole) => void;
  user: User | null;            // the person acting in the current role
  owners: User[];               // control owners (for the owner picker / assignment)
  ownerId: number | null;
  setOwnerId: (id: number) => void;
  users: User[];
  isOfficer: boolean;
};

const Ctx = createContext<Session | null>(null);
const KEY = "complyx.session";

function load(): { role: UserRole; ownerId: number | null } {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) ?? "null");
    if (v && ["officer", "owner", "employee"].includes(v.role)) return v;
  } catch { /* storage unavailable - fall back to defaults */ }
  return { role: "officer", ownerId: null };
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const initial = load();
  const [role, setRole] = useState<UserRole>(initial.role);
  const [ownerId, setOwnerId] = useState<number | null>(initial.ownerId);
  const users = useUsers().data ?? [];

  useEffect(() => {
    try { localStorage.setItem(KEY, JSON.stringify({ role, ownerId })); } catch { /* ignore */ }
  }, [role, ownerId]);

  const value = useMemo<Session>(() => {
    const owners = users.filter((u) => u.role === "owner");
    const pick = (r: UserRole) => users.find((u) => u.role === r) ?? null;
    const user =
      role === "owner" ? owners.find((u) => u.id === ownerId) ?? owners[0] ?? null : pick(role);
    return { role, setRole, user, owners, ownerId: role === "owner" ? user?.id ?? null : ownerId,
             setOwnerId, users, isOfficer: role === "officer" };
  }, [role, ownerId, users]);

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
