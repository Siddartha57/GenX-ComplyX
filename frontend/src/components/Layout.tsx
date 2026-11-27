import { useEffect, useState, type FormEvent } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import type { UserRole } from "@/api/client";
import { useDashboard, useHealth } from "@/api/hooks";
import { roleLabel, useSession } from "@/context/session";
import { Avatar, Icon } from "./ui";

type NavItem = { to: string; label: string; icon: string; roles: UserRole[] };
const ALL: UserRole[] = ["officer", "owner", "employee"];
export const NAV: NavItem[] = [
  { to: "/", label: "Dashboard", icon: "grid", roles: ["officer", "owner"] },
  { to: "/ingest", label: "Ingest Circulars", icon: "upload", roles: ["officer"] },
  { to: "/circulars", label: "Circulars", icon: "file", roles: ["officer", "owner"] },
  { to: "/review", label: "Review Queue", icon: "review", roles: ["officer", "owner"] },
  { to: "/actions", label: "Action Items", icon: "check", roles: ["officer", "owner"] },
  { to: "/policies", label: "Policies & Controls", icon: "shield", roles: ["officer", "owner"] },
  { to: "/audit", label: "Audit Trail", icon: "history", roles: ["officer", "owner"] },
  { to: "/ask", label: "Ask Policy", icon: "chat", roles: ALL },
];

export function allowed(path: string, role: UserRole) {
  const item = [...NAV].sort((a, b) => b.to.length - a.to.length)
    .find((n) => (n.to === "/" ? path === "/" : path.startsWith(n.to)));
  return !item || item.roles.includes(role);
}

export default function Layout() {
  const { role, setRole, user, owners, setOwnerId } = useSession();
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const navigate = useNavigate();
  const location = useLocation();
  const dashboard = useDashboard();
  const health = useHealth();
  const pending = dashboard.data?.pending_review ?? 0;

  useEffect(() => { setOpen(false); window.scrollTo(0, 0); }, [location.pathname]);
  // switching role away from a page that role can't use -> go to its home
  useEffect(() => {
    if (!allowed(location.pathname, role)) navigate(role === "employee" ? "/ask" : "/", { replace: true });
  }, [role, location.pathname, navigate]);

  const onSearch = (e: FormEvent) => {
    e.preventDefault();
    if (search.trim()) navigate(`/search?q=${encodeURIComponent(search.trim())}`);
  };

  return (
    <div className="app">
      <div className={`backdrop ${open ? "show" : ""}`} onClick={() => setOpen(false)} />
      <aside className={`sidebar ${open ? "open" : ""}`}>
        <div className="brand"><span className="brand-mark">CX</span><div>Comply<span>X</span><small>AI compliance copilot</small></div></div>
        <div className="company"><span>AF</span><div><strong>Acme FinServ Ltd.</strong><small>Fictional demo company</small></div></div>
        <nav aria-label="Main">
          {NAV.filter((n) => n.roles.includes(role)).map((n) => (
            <NavLink key={n.to} to={n.to} end={n.to === "/"} className={({ isActive }) => (isActive ? "active" : "")}>
              <Icon name={n.icon} /><span>{n.label}</span>
              {n.to === "/review" && pending > 0 && <b>{pending}</b>}
            </NavLink>
          ))}
        </nav>
        <div className="trust"><Icon name="shield" size={20} /><div><b>Human-in-the-loop</b>
          <span>AI findings require officer approval{health.data ? ` · AI: ${String(health.data.llm_mode)}` : ""}</span></div></div>
      </aside>

      <div className="shell">
        <header>
          <button className="mobile-menu" onClick={() => setOpen(!open)} aria-label="Open menu"><Icon name="menu" /></button>
          {role !== "employee" && (
            <form className="search header-search" onSubmit={onSearch} role="search">
              <Icon name="search" />
              <input value={search} onChange={(e) => setSearch(e.target.value)}
                     placeholder="Search obligations, circulars, policies, controls…" aria-label="Search" />
            </form>
          )}
          {role === "officer" && (
            <button className="bell" onClick={() => navigate("/review")} title="Pending reviews">
              <Icon name="bell" /><span>{pending} pending review{pending === 1 ? "" : "s"}</span>
            </button>
          )}
          <select value={role} onChange={(e) => setRole(e.target.value as UserRole)} aria-label="Role"
                  style={{ marginLeft: role === "employee" ? "auto" : undefined }}>
            {(["officer", "owner", "employee"] as UserRole[]).map((r) => <option key={r} value={r}>{roleLabel[r]}</option>)}
          </select>
          {role === "owner" && owners.length > 0 && (
            <select className="owner-select" value={user?.id ?? ""} onChange={(e) => setOwnerId(Number(e.target.value))}
                    aria-label="Acting as owner">
              {owners.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
            </select>
          )}
          <div className="user"><Avatar name={user?.name} /><div><strong>{user?.name ?? "—"}</strong><small>{roleLabel[role]}</small></div></div>
        </header>
        <main><Outlet /></main>
      </div>
    </div>
  );
}
