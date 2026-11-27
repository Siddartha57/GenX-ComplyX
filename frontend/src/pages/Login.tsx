import { useState, type FormEvent, type KeyboardEvent } from "react";
import { Navigate, useLocation } from "react-router-dom";
import type { UserRole } from "@/api/client";
import { useDemoAccounts } from "@/api/hooks";
import { allowed } from "@/components/Layout";
import { Icon } from "@/components/ui";
import { roleHome, roleLabel, useSession } from "@/context/session";

const ROLES: { role: UserRole; short: string; text: string }[] = [
  { role: "officer", short: "Officer", text: "Ingest circulars, review AI findings, assign work and manage users." },
  { role: "owner", short: "Owner", text: "See approved findings and work through the action items assigned to you." },
  { role: "employee", short: "Employee", text: "Ask the policy assistant questions about approved company policies." },
];

export default function Login() {
  const { user, login, notice } = useSession();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from;
  const demo = useDemoAccounts();
  const [role, setRole] = useState<UserRole>("officer");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // logged in (just now, or already): go back to the page that sent us here if this role may see it,
  // otherwise to the role's home ("/" only means "the app", not a specific page)
  const back = from && from !== "/" && from !== "/login" && allowed(from, user?.role ?? "employee");
  if (user) return <Navigate to={back ? from : roleHome[user.role]} replace />;

  const index = ROLES.findIndex((r) => r.role === role);
  const pick = (r: UserRole) => { setRole(r); setError(null); };
  const onSliderKey = (e: KeyboardEvent) => {
    const step = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 0;
    if (!step) return;
    e.preventDefault();
    const next = ROLES[(index + step + ROLES.length) % ROLES.length].role;
    pick(next);
    document.getElementById(`role-${next}`)?.focus();
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!username.trim() || !password) { setError("Enter your username and password."); return; }
    setBusy(true);
    setError(null);
    try {
      await login(username.trim(), password, role);      // re-renders with `user` set -> <Navigate> above
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
      setBusy(false);
    }
  };

  const accounts = (demo.data ?? []).filter((a) => a.role === role);

  return (
    <div className="login-page">
      <section className="login-brand">
        <div className="brand"><span className="brand-mark">CX</span><div>Comply<span>X</span><small>AI compliance copilot</small></div></div>
        <div className="login-pitch">
          <h1>Regulatory change, mapped to your controls.</h1>
          <ul>
            <li><Icon name="file" /> Read RBI, SEBI, IRDAI and DPDP circulars and pull out every obligation, with its clause cited</li>
            <li><Icon name="shield" /> Find gaps against your policies and control register</li>
            <li><Icon name="check" /> An officer approves every AI finding, and each decision is audited</li>
          </ul>
        </div>
        <small className="login-foot">Acme FinServ Ltd. · fictional demo company</small>
      </section>

      <section className="login-panel">
        <form className="login-card card" onSubmit={submit} noValidate>
          <h2>Sign in</h2>
          <p className="muted">Choose your role, then enter your username and password.</p>

          <div className="role-slider" role="radiogroup" aria-label="Sign in as" onKeyDown={onSliderKey}
               style={{ ["--i" as string]: index }}>
            <span className="thumb" aria-hidden="true" />
            {ROLES.map((r) => (
              <button key={r.role} id={`role-${r.role}`} type="button" role="radio" aria-checked={role === r.role}
                      tabIndex={role === r.role ? 0 : -1} className={role === r.role ? "active" : ""}
                      onClick={() => pick(r.role)} aria-label={roleLabel[r.role]} title={roleLabel[r.role]}>
                {r.short}
              </button>
            ))}
          </div>
          <p className="role-hint">{ROLES[index].text}</p>

          {notice && !error && <div className="notice warn">{notice}</div>}

          <label className="login-field">Username
            <input value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username"
                   autoCapitalize="none" spellCheck={false} autoFocus />
          </label>
          <div className="login-field">
            <label htmlFor="login-password">Password</label>
            <span className="pw-wrap">
              <input id="login-password" type={showPw ? "text" : "password"} value={password}
                     onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" />
              <button type="button" className="text-btn" onClick={() => setShowPw(!showPw)}
                      aria-label={showPw ? "Hide password" : "Show password"}>{showPw ? "Hide" : "Show"}</button>
            </span>
          </div>

          {error && <div className="error-box" role="alert"><span>{error}</span></div>}

          <button className="primary login-submit" type="submit" disabled={busy}>
            {busy ? <><span className="spinner small" /> Signing in…</> : <>Sign in as {roleLabel[role]} <Icon name="arrow" /></>}
          </button>

          {accounts.length > 0 && (
            <div className="demo-accounts">
              <b>Demo accounts · {roleLabel[role]}</b>
              <span className="muted small-text">Click one to fill in the form.</span>
              <div>
                {accounts.map((a) => (
                  <button type="button" key={a.username} className="demo-chip"
                          onClick={() => { setUsername(a.username); setPassword(a.password); setError(null); }}>
                    <strong>{a.name}</strong><small>{a.department}</small>
                    <code>{a.username} / {a.password}</code>
                  </button>
                ))}
              </div>
            </div>
          )}
          {demo.isError && <p className="muted small-text">Cannot reach the ComplyX API — is the backend running?</p>}
        </form>
      </section>
    </div>
  );
}
