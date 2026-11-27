import { DndContext, PointerSensor, TouchSensor, useDraggable, useDroppable, useSensor, useSensors, type DragEndEvent } from "@dnd-kit/core";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import type { ActionItem, ActionStatus } from "@/api/client";
import { useActions, useUpdateAction } from "@/api/hooks";
import { Avatar, Citation, Drawer, Empty, ErrorBox, Icon, Loading, PageHead, Pill, Redline, SeverityPill } from "@/components/ui";
import { useSession } from "@/context/session";
import { useToast } from "@/context/toast";
import { actionLabel, downloadCsv, fmtDate } from "@/lib/format";
import { useDebounced } from "@/lib/hooks";

const COLUMNS: { status: Exclude<ActionStatus, "draft" | "cancelled">; dot: string }[] = [
  { status: "open", dot: "" }, { status: "in_progress", dot: "in-progress" }, { status: "done", dot: "done" },
];
// mirrors backend rules (services/review.py) so invalid drops are explained before calling the API
const ALLOWED: Record<string, ActionStatus[]> = { open: ["in_progress", "done"], in_progress: ["open", "done"], done: ["in_progress"] };
const COLUMN_PAGE = 20;

export default function ActionItems() {
  const { role, user, isOfficer, owners } = useSession();
  const navigate = useNavigate();
  const notify = useToast();
  const [search, setSearch] = useState("");
  const [ownerFilter, setOwnerFilter] = useState("");
  const [showCancelled, setShowCancelled] = useState(false);
  const [detail, setDetail] = useState<ActionItem | null>(null);
  const [overColumn, setOverColumn] = useState<string | null>(null);
  const q = useDebounced(search);
  const ownerId = role === "owner" ? user?.id : ownerFilter ? Number(ownerFilter) : undefined;
  const actions = useActions({ owner_id: ownerId, q: q || undefined, limit: 500 }, role !== "owner" || !!user);
  const update = useUpdateAction();
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 6 } }),
                             useSensor(TouchSensor, { activationConstraint: { delay: 180, tolerance: 6 } }));

  const canMove = (a: ActionItem) => isOfficer || (role === "owner" && a.owner?.id === user?.id);

  const move = (a: ActionItem, to: ActionStatus) => {
    if (a.status === to || !user) return;
    if (!canMove(a)) { notify("Only the action's owner or a compliance officer can move it.", "error"); return; }
    if (!ALLOWED[a.status]?.includes(to)) { notify(`Can't move from ${actionLabel[a.status]} to ${actionLabel[to]}.`, "error"); return; }
    update.mutate({ id: a.id, body: { status: to as "open" | "in_progress" | "done", actor_id: user.id, comment: "" } }, {
      onSuccess: () => notify(`${a.code} moved to ${actionLabel[to]} — logged to audit trail.`),
      onError: (e) => notify(e.message, "error"),
    });
  };

  const onDragEnd = (e: DragEndEvent) => {
    setOverColumn(null);
    const a = actions.data?.items.find((x) => x.id === e.active.id);
    const to = e.over?.id as ActionStatus | undefined;
    if (a && to) move(a, to);
  };

  const all = actions.data?.items ?? [];
  const cancelled = all.filter((a) => a.status === "cancelled");

  const exportCsv = () => downloadCsv("complyx-action-items.csv",
    ["Code", "Title", "Owner", "Status", "Severity", "Due date", "Overdue", "Regulator", "Clause", "Finding", "Policy"],
    all.map((a) => [a.code, a.title, a.owner?.name, actionLabel[a.status], a.severity, a.due_date, a.is_overdue ? "yes" : "",
                    a.regulator, a.clause_ref, a.finding_code, a.policy_code]));

  return (
    <>
      <PageHead eyebrow="REMEDIATION WORKSPACE" title="Action Items" description="Turn approved findings into accountable, auditable work. Drag cards between columns.">
        <button className="secondary" onClick={exportCsv} disabled={!all.length}>Export actions <Icon name="download" /></button>
      </PageHead>

      {role === "owner" && user && (
        <div className="role-banner"><Avatar name={user.name} />
          <div><b>You have {all.filter((a) => a.status === "open" || a.status === "in_progress").length} open actions from approved regulatory findings.</b>
            <span>Only tasks assigned to you are shown in Control Owner view.</span></div></div>
      )}

      <div className="filters">
        <input type="search" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search actions…" aria-label="Search actions" />
        {isOfficer && (
          <select value={ownerFilter} onChange={(e) => setOwnerFilter(e.target.value)} aria-label="Owner">
            <option value="">All owners</option>{owners.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
          </select>)}
      </div>

      {actions.isPending ? <Loading label="Loading actions…" /> : actions.isError ? <ErrorBox error={actions.error} onRetry={() => actions.refetch()} /> :
        all.length === 0 && !q ? (
          <Empty icon="✓" title="No action items yet" text="Actions appear here once a compliance officer approves a finding.">
            {isOfficer && <button className="primary" onClick={() => navigate("/review")}>Go to Review Queue</button>}
          </Empty>
        ) : (
          <DndContext sensors={sensors} onDragEnd={onDragEnd} onDragOver={(e) => setOverColumn((e.over?.id as string) ?? null)} onDragCancel={() => setOverColumn(null)}>
            <div className={`kanban ${showCancelled ? "with-cancelled" : ""}`}>
              {COLUMNS.map((c) => (
                <Column key={c.status} status={c.status} dot={c.dot} over={overColumn === c.status}
                        items={all.filter((a) => a.status === c.status)} canMove={canMove} onMove={move} onOpen={setDetail} />
              ))}
              {showCancelled ? (
                <section className="kanban-col">
                  <div className="kanban-head"><span><i /><b>Rejected / Cancelled</b></span>
                    <button className="text-btn" onClick={() => setShowCancelled(false)}>Collapse</button></div>
                  <div className="kanban-body">{cancelled.length ? cancelled.map((a) => <Card key={a.id} a={a} draggable={false} onMove={move} onOpen={setDetail} />)
                    : <p className="muted small-text">None.</p>}</div>
                </section>
              ) : (
                <button className="kanban-col collapsed" onClick={() => setShowCancelled(true)} style={{ border: 0, cursor: "pointer" }}
                        aria-label="Show cancelled actions">
                  <div className="kanban-head"><span><i /><b>Rejected / Cancelled</b></span><Pill>{cancelled.length}</Pill></div>
                </button>
              )}
            </div>
          </DndContext>
        )}

      {detail && (
        <Drawer onClose={() => setDetail(null)}>
          <SeverityPill severity={detail.severity} /> <Pill tone={detail.is_overdue ? "critical" : "pending"}>{actionLabel[detail.status]}{detail.is_overdue ? " · overdue" : ""}</Pill>
          <small>ACTION {detail.code} · FINDING {detail.finding_code}</small>
          <h2>{detail.title}</h2>
          <p>{detail.description}</p>
          <div className="section-block"><h4>Owner &amp; deadline</h4><p>{detail.owner?.name ?? "—"} · due {fmtDate(detail.due_date)}</p></div>
          <div className="section-block"><h4>Source</h4><p>{detail.regulator} circular {detail.document_code}, clause § {detail.clause_ref}</p></div>
          {detail.policy_code && (
            <div className="redline"><span>PROPOSED POLICY UPDATE · {detail.policy_code}</span>
              {detail.policy_proposed_text ? <Redline before={detail.policy_current_text} after={detail.policy_proposed_text} /> : <p className="muted">No wording change.</p>}</div>)}
          <h3>Links</h3>
          <Link className="primary" to={`/review/${detail.finding_id}`}>View finding <Icon name="arrow" /></Link>{" "}
          <Link className="secondary" to={`/audit?q=${detail.code}`}>Audit trail</Link>
        </Drawer>
      )}
    </>
  );
}

function Column({ status, dot, items, over, canMove, onMove, onOpen }: {
  status: ActionStatus; dot: string; items: ActionItem[]; over: boolean;
  canMove: (a: ActionItem) => boolean; onMove: (a: ActionItem, to: ActionStatus) => void; onOpen: (a: ActionItem) => void;
}) {
  const { setNodeRef } = useDroppable({ id: status });
  const [shown, setShown] = useState(COLUMN_PAGE);
  return (
    <section ref={setNodeRef} className={`kanban-col ${over ? "drop-target" : ""}`} aria-label={actionLabel[status]}>
      <div className="kanban-head"><span><i className={dot} /><b>{actionLabel[status]}</b></span><Pill>{items.length}</Pill></div>
      <div className="kanban-body">
        {items.slice(0, shown).map((a) => <Card key={a.id} a={a} draggable={canMove(a)} onMove={onMove} onOpen={onOpen} />)}
        {items.length > shown && <button className="show-more" onClick={() => setShown(shown + COLUMN_PAGE)}>Show {Math.min(COLUMN_PAGE, items.length - shown)} more</button>}
        {items.length === 0 && <p className="muted small-text" style={{ textAlign: "center", padding: 12 }}>Drop cards here</p>}
      </div>
    </section>
  );
}

function Card({ a, draggable, onMove, onOpen }: {
  a: ActionItem; draggable: boolean; onMove: (a: ActionItem, to: ActionStatus) => void; onOpen: (a: ActionItem) => void;
}) {
  const { attributes, listeners, setNodeRef, transform, isDragging } = useDraggable({ id: a.id, disabled: !draggable });
  const style = transform ? { transform: `translate(${transform.x}px, ${transform.y}px)`, zIndex: 30, position: "relative" as const } : undefined;
  const locked = a.status === "cancelled";
  return (
    <article ref={setNodeRef} style={style} className={`task-card ${isDragging ? "dragging" : ""}`} {...(draggable ? listeners : {})} {...attributes}
             data-testid={`card-${a.code}`}>
      <div><SeverityPill severity={a.severity} /><small className="muted">{a.code}</small></div>
      <h3><button onClick={() => onOpen(a)} onPointerDown={(e) => e.stopPropagation()}>{a.title}</button></h3>
      <Citation>{a.regulator} § {a.clause_ref}</Citation>
      <div className="task-meta">
        <span><Avatar name={a.owner?.name} small />{a.owner?.name ?? "—"}</span>
        <b className={a.is_overdue ? "overdue" : ""}>{a.is_overdue ? "Overdue · " : ""}{fmtDate(a.due_date)}</b>
      </div>
      <div className="task-foot" onPointerDown={(e) => e.stopPropagation()}>
        {locked ? <Pill tone="critical">Cancelled</Pill> : (
          <select value={a.status} onChange={(e) => onMove(a, e.target.value as ActionStatus)} disabled={!draggable} aria-label={`Status of ${a.code}`}>
            {(["open", "in_progress", "done"] as ActionStatus[]).map((s) => <option key={s} value={s}>{actionLabel[s]}</option>)}
          </select>)}
        <Link to={`/review/${a.finding_id}`}>View finding <Icon name="arrow" size={12} /></Link>
      </div>
    </article>
  );
}
