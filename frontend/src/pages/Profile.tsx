import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import type { UserRole } from "@/api/client";
import { useActions, useChangePassword, useDashboard } from "@/api/hooks";
import { Avatar, Icon, PageHead, Pill } from "@/components/ui";
import { roleLabel, useSession } from "@/context/session";
import { useToast } from "@/context/toast";
import { fmtDateTime } from "@/lib/format";

const CAN: Record<UserRole, string[]> = {
  officer: [
    "Ingest regulatory circulars and run the AI analysis",
    "Approve, edit or reject every AI finding",
    "Move any action item and reassign owners",
    "Add users, change roles and reset passwords",
    "See the full audit trail and export it",
  ],
  owner: [
    "Work on the action items assigned to you",
    "See approved findings, circulars, policies and controls",
    "See the audit trail",
    "Ask the policy assistant",
  ],
  employee: [
    "Ask the policy assistant questions about approved company policies",
    "Raise a question to the Compliance team when no policy covers it",
  ],
};

/** "My profile" - who you are, what your role allows, your work at a glance, change password. */
export default function Profile() {
  const { user, role, logout, expiresAt } = useSession();
  const navigate = useNavigate();
  if (!user) return null;

  return (
    <>
      <PageHead eyebrow="MY ACCOUNT" title="Profile" description="Your details, what your role can do, and your password." />

      <div className="profile-grid">
        <section className="card profile-card">
          <div className="profile-id">
            <Avatar name={user.name} />
            <div>
              <h2>{user.name}</h2>
              <Pill tone={role === "officer" ? "ai" : role === "owner" ? "blue" : "neutral"}>{roleLabel[role]}</Pill>
            </div>
          </div>
          <dl className="profile-facts">
            <div><dt>Username</dt><dd>{user.username ?? "—"}</dd></div>
            <div><dt>Department</dt><dd>{user.department || "—"}</dd></div>
            <div><dt>Account</dt><dd><Pill tone={user.is_active ? "success" : "critical"}>{user.is_active ? "Active" : "Deactivated"}</Pill></dd></div>
            <div><dt>Signed in until</dt><dd>{expiresAt ? fmtDateTime(expiresAt) : "—"}</dd></div>
          </dl>
          <button className="secondary" onClick={() => { logout(); navigate("/login", { replace: true }); }}>
            <Icon name="logout" /> Sign out
          </button>
        </section>

        <section className="card profile-card">
          <h3>What you can do as {roleLabel[role]}</h3>
          <ul className="can-list">{CAN[role].map((c) => <li key={c}><Icon name="check" size={16} />{c}</li>)}</ul>
          {role !== "officer" && <p className="muted small-text">Need more access? Ask a compliance officer to change your role.</p>}
        </section>

        <MyWork />
        <ChangePassword />
      </div>
    </>
  );
}

function MyWork() {
  const { user, role, isOfficer } = useSession();
  const dash = useDashboard(isOfficer);
  const mine = useActions({ owner_id: user?.id, limit: 500 }, role === "owner" && !!user);

  if (role === "employee")
    return (
      <section className="card profile-card">
        <h3>Your shortcut</h3>
        <p className="muted">Answers come only from approved company policies, with the sections they are based on.</p>
        <Link className="primary" to="/ask"><Icon name="chat" /> Ask a policy question</Link>
      </section>
    );

  if (isOfficer) {
    const d = dash.data;
    return (
      <section className="card profile-card">
        <h3>Your work</h3>
        <div className="mini-stats">
          <Link to="/review"><b>{d?.pending_review ?? "–"}</b><span>findings waiting for your review</span></Link>
          <Link to="/review?status=all&severity=critical"><b>{d?.critical_gaps ?? "–"}</b><span>critical gaps open</span></Link>
          <Link to="/actions"><b>{d?.overdue_actions ?? "–"}</b><span>overdue actions</span></Link>
        </div>
      </section>
    );
  }

  const items = mine.data?.items ?? [];
  const count = (s: string) => items.filter((a) => a.status === s).length;
  return (
    <section className="card profile-card">
      <h3>Your action items</h3>
      <div className="mini-stats">
        <Link to="/actions"><b>{mine.data ? count("open") : "–"}</b><span>open</span></Link>
        <Link to="/actions"><b>{mine.data ? count("in_progress") : "–"}</b><span>in progress</span></Link>
        <Link to="/actions"><b>{mine.data ? items.filter((a) => a.is_overdue).length : "–"}</b><span>overdue</span></Link>
        <Link to="/actions"><b>{mine.data ? count("done") : "–"}</b><span>done</span></Link>
      </div>
    </section>
  );
}

function ChangePassword() {
  const change = useChangePassword();
  const notify = useToast();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!current) return setError("Enter your current password.");
    if (next.length < 8) return setError("The new password must be at least 8 characters.");
    if (next !== confirm) return setError("The new passwords don't match.");
    setError(null);
    change.mutate({ current_password: current, new_password: next }, {
      onSuccess: () => { notify("Password changed. Use the new one next time you sign in."); setCurrent(""); setNext(""); setConfirm(""); },
      onError: (err) => setError(err.message),
    });
  };

  return (
    <section className="card profile-card">
      <h3>Change password</h3>
      <form className="edit-grid user-form" onSubmit={submit} noValidate>
        <label>Current password<input type="password" value={current} onChange={(e) => setCurrent(e.target.value)} autoComplete="current-password" /></label>
        <label>New password<input type="password" value={next} onChange={(e) => setNext(e.target.value)} autoComplete="new-password" />
          <span className="field-hint">At least 8 characters.</span></label>
        <label>Confirm new password<input type="password" value={confirm} onChange={(e) => setConfirm(e.target.value)} autoComplete="new-password" /></label>
        {error && <div className="error-box" role="alert"><span>{error}</span></div>}
        <div><button className="primary" type="submit" disabled={change.isPending}>{change.isPending ? "Saving…" : "Change password"}</button></div>
      </form>
    </section>
  );
}
