import { useEffect, useState, type FormEvent } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import type { UserRole } from "@/api/client";
import { useDashboard, useHealth } from "@/api/hooks";
import { roleHome, roleLabel, useSession } from "@/context/session";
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
  { to: "/users", label: "Users", icon: "users", roles: ["officer"] },
];
// pages reachable by link but not in the menu
const EXTRA: NavItem[] = [
  { to: "/search", label: "Search", icon: "search", roles: ["officer", "owner"] },
  { to: "/profile", label: "Profile", icon: "users", roles: ALL },
];

export function allowed(path: string, role: UserRole) {
  const item = [...NAV, ...EXTRA].sort((a, b) => b.to.length - a.to.length)
    .find((n) => (n.to === "/" ? path === "/" : path.startsWith(n.to)));
  return !item || item.roles.includes(role);
}

export default function Layout() {
  const { role, user, isStaff, isOfficer, logout } = useSession();
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const navigate = useNavigate();
  const location = useLocation();
  const dashboard = useDashboard(isStaff);
  const health = useHealth();
  const pending = dashboard.data?.pending_review ?? 0;

  useEffect(() => { setOpen(false); window.scrollTo(0, 0); }, [location.pathname]);
  // a page this role can't use (typed URL, old bookmark) -> the role's home page
  useEffect(() => {
    if (!allowed(location.pathname, role)) navigate(roleHome[role], { replace: true });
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
          {isOfficer && (
            <button className="bell" onClick={() => navigate("/review")} title="Pending reviews">
              <Icon name="bell" /><span>{pending} pending review{pending === 1 ? "" : "s"}</span>
            </button>
          )}
          <NavLink to="/profile" className={({ isActive }) => `user user-link ${isActive ? "active" : ""}`}
                   style={{ marginLeft: role === "employee" ? "auto" : undefined }} data-testid="current-user"
                   title="My profile" aria-label={`My profile (${user?.name ?? ""})`}>
            <Avatar name={user?.name} /><div><strong>{user?.name ?? "—"}</strong><small>{roleLabel[role]}</small></div>
          </NavLink>
          <button className="secondary sign-out" onClick={() => { logout(); navigate("/login", { replace: true }); }}
                  title="Sign out" aria-label="Sign out"><Icon name="logout" /><span>Sign out</span></button>
        </header>
        <main><Outlet /></main>
      </div>
    </div>
  );
}
