import { useEffect, useMemo, useState, type FormEvent } from "react";
import type { User, UserRole } from "@/api/client";
import { useAllUsers, useCreateUser, useUpdateUser } from "@/api/hooks";
import { Avatar, Drawer, Empty, ErrorBox, Icon, Loading, PageHead, Pagination, Pill } from "@/components/ui";
import { roleLabel, useSession } from "@/context/session";
import { useToast } from "@/context/toast";

const PAGE = 10;
const ROLES: UserRole[] = ["officer", "owner", "employee"];
const roleTone: Record<UserRole, string> = { officer: "ai", owner: "blue", employee: "neutral" };

type Editing = { mode: "new" } | { mode: "edit"; user: User };

/** Officer-only: add users, change role/department, reset passwords, deactivate accounts. */
export default function Users() {
  const users = useAllUsers();
  const [search, setSearch] = useState("");
  const [role, setRole] = useState<UserRole | "">("");
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<Editing | null>(null);

  const filtered = useMemo(() => {
    const needle = search.trim().toLowerCase();
    return (users.data ?? []).filter((u) => (!role || u.role === role) &&
      (!needle || `${u.name} ${u.username ?? ""} ${u.department}`.toLowerCase().includes(needle)));
  }, [users.data, search, role]);
  useEffect(() => { setPage(1); }, [search, role]);

  return (
    <>
      <PageHead eyebrow="ACCESS" title="Users"
                description="Who can sign in, and with which role. Deactivated users cannot log in or be assigned work.">
        <button className="primary" onClick={() => setEditing({ mode: "new" })}><Icon name="plus" /> Add user</button>
      </PageHead>

      <section className="card">
        <div className="table-tools">
          <div className="search small"><Icon name="search" />
            <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search name, username, department…" aria-label="Search users" /></div>
          <select value={role} onChange={(e) => setRole(e.target.value as UserRole | "")} aria-label="Filter by role">
            <option value="">All roles</option>{ROLES.map((r) => <option key={r} value={r}>{roleLabel[r]}</option>)}
          </select>
        </div>
        {users.isPending ? <Loading /> : users.isError ? <div style={{ padding: 14 }}><ErrorBox error={users.error} onRetry={() => users.refetch()} /></div>
          : filtered.length === 0 ? <Empty icon="?" title="No users match" /> : (
          <>
            <div className="table-wrap"><table>
              <thead><tr><th>User</th><th>Role</th><th>Department</th><th>Status</th><th /></tr></thead>
              <tbody>{filtered.slice((page - 1) * PAGE, page * PAGE).map((u) => (
                <tr key={u.id} onClick={() => setEditing({ mode: "edit", user: u })} data-testid={`user-${u.username}`}>
                  <td><span className="owner"><Avatar name={u.name} small /><span><b>{u.name}</b><br /><small className="muted">{u.username ?? "no login"}</small></span></span></td>
                  <td><Pill tone={roleTone[u.role]}>{roleLabel[u.role]}</Pill></td>
                  <td>{u.department || "—"}</td>
                  <td><Pill tone={u.is_active ? "success" : "critical"}>{u.is_active ? "Active" : "Deactivated"}</Pill></td>
                  <td className="nowrap"><button className="text-btn" onClick={(e) => { e.stopPropagation(); setEditing({ mode: "edit", user: u }); }}>Edit <Icon name="chevron" size={14} /></button></td>
                </tr>))}
              </tbody></table></div>
            <Pagination page={page} pageSize={PAGE} total={filtered.length} onChange={setPage} />
          </>)}
      </section>

      {editing && (
        <Drawer onClose={() => setEditing(null)}>
          {editing.mode === "new"
            ? <NewUserForm onDone={() => setEditing(null)} />
            : <EditUserForm key={editing.user.id} user={editing.user} onDone={() => setEditing(null)} />}
        </Drawer>
      )}
    </>
  );
}

function NewUserForm({ onDone }: { onDone: () => void }) {
  const create = useCreateUser();
  const notify = useToast();
  const [f, setF] = useState({ name: "", username: "", password: "", role: "owner" as UserRole, department: "" });
  const [error, setError] = useState<string | null>(null);
  const set = (k: keyof typeof f, v: string) => setF((x) => ({ ...x, [k]: v }));

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (f.name.trim().length < 2) return setError("Enter the person's full name.");
    if (!/^[A-Za-z0-9._-]{3,60}$/.test(f.username.trim())) return setError("Username: at least 3 letters, digits, dots, dashes or underscores.");
    if (f.password.length < 8) return setError("Password must be at least 8 characters.");
    setError(null);
    create.mutate({ ...f, name: f.name.trim(), username: f.username.trim(), department: f.department.trim() }, {
      onSuccess: (u) => { notify(`${u.name} can now sign in as ${roleLabel[u.role]} with username “${u.username}”.`); onDone(); },
      onError: (err) => setError(err.message),
    });
  };

  return (
    <form onSubmit={submit} noValidate>
      <small>NEW USER</small>
      <h2>Add a user</h2>
      <p>Share the username and starting password with them; you can reset it later.</p>
      <div className="edit-grid user-form">
        <label>Full name<input value={f.name} onChange={(e) => set("name", e.target.value)} autoFocus /></label>
        <label>Username<input value={f.username} onChange={(e) => set("username", e.target.value)} autoCapitalize="none" spellCheck={false} /></label>
        <label>Role<select value={f.role} onChange={(e) => set("role", e.target.value)}>
          {ROLES.map((r) => <option key={r} value={r}>{roleLabel[r]}</option>)}</select></label>
        <label>Department<input value={f.department} onChange={(e) => set("department", e.target.value)} /></label>
        <label>Starting password<input type="password" value={f.password} onChange={(e) => set("password", e.target.value)} autoComplete="new-password" />
          <span className="field-hint">At least 8 characters.</span></label>
      </div>
      {error && <div className="error-box" role="alert"><span>{error}</span></div>}
      <button className="primary" type="submit" disabled={create.isPending}>{create.isPending ? "Creating…" : "Create user"}</button>{" "}
      <button className="secondary" type="button" onClick={onDone}>Cancel</button>
    </form>
  );
}

function EditUserForm({ user, onDone }: { user: User; onDone: () => void }) {
  const { user: me } = useSession();
  const update = useUpdateUser();
  const notify = useToast();
  const self = me?.id === user.id;
  const [role, setRole] = useState<UserRole>(user.role);
  const [department, setDepartment] = useState(user.department);
  const [active, setActive] = useState(user.is_active);
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (password && password.length < 8) return setError("New password must be at least 8 characters.");
    const body = {
      ...(role !== user.role ? { role } : {}),
      ...(department.trim() !== user.department ? { department: department.trim() } : {}),
      ...(active !== user.is_active ? { is_active: active } : {}),
      ...(password ? { password } : {}),
    };
    if (Object.keys(body).length === 0) return setError("Nothing has changed.");
    setError(null);
    update.mutate({ id: user.id, body }, {
      onSuccess: () => { notify(`${user.name} updated. Logged to audit trail.`); onDone(); },
      onError: (err) => setError(err.message),
    });
  };

  return (
    <form onSubmit={submit} noValidate>
      <small>USER · {user.username ?? "no login"}</small>
      <h2>{user.name}</h2>
      <p>Changing the role or deactivating the account signs the user out straight away.</p>
      <div className="edit-grid user-form">
        <label>Role<select value={role} onChange={(e) => setRole(e.target.value as UserRole)} disabled={self}>
          {ROLES.map((r) => <option key={r} value={r}>{roleLabel[r]}</option>)}</select>
          {self && <span className="field-hint">You can’t change your own role.</span>}</label>
        <label>Department<input value={department} onChange={(e) => setDepartment(e.target.value)} /></label>
        <label className="check-row"><input type="checkbox" checked={active} onChange={(e) => setActive(e.target.checked)} disabled={self} />
          Account active {self && <span className="field-hint">You can’t deactivate yourself.</span>}</label>
        <label>Reset password<input type="password" value={password} onChange={(e) => setPassword(e.target.value)}
                                    placeholder="Leave empty to keep the current one" autoComplete="new-password" /></label>
      </div>
      {error && <div className="error-box" role="alert"><span>{error}</span></div>}
      <button className="primary" type="submit" disabled={update.isPending}>{update.isPending ? "Saving…" : "Save changes"}</button>{" "}
      <button className="secondary" type="button" onClick={onDone}>Cancel</button>
    </form>
  );
}
