import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import type { Coverage, FindingDetail, FindingEdits, FindingListItem, ReviewStatus, Severity } from "@/api/client";
import { useDocuments, useFinding, useFindings, useReview } from "@/api/hooks";
import {
  AiMeta, Avatar, Citation, Empty, ErrorBox, Icon, Loading, PageHead, Pagination, Pill, Redline, ReviewSection, SeverityPill,
} from "@/components/ui";
import { useSession } from "@/context/session";
import { useToast } from "@/context/toast";
import {
  actionLabel, COVERAGES, coverageLabel, fmtDate, fmtDateTime, pct, regulatorTone, reviewLabel, reviewTone, SEVERITIES, severityLabel,
} from "@/lib/format";
import { useDebounced } from "@/lib/hooks";

const PAGE = 8;
const STATUS_OPTIONS: { value: string; label: string }[] = [
  { value: "pending", label: "Pending" }, { value: "approved", label: "Approved" },
  { value: "edited", label: "Edited" }, { value: "rejected", label: "Rejected" }, { value: "all", label: "All" },
];

export default function ReviewQueue() {
  const { findingId } = useParams();
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const status = params.get("status") ?? "pending";
  const severity = params.get("severity") ?? "";
  const regulator = params.get("regulator") ?? "";
  const document = params.get("document") ?? "";
  const page = Number(params.get("page") ?? 1);
  const [search, setSearch] = useState(params.get("q") ?? "");
  const q = useDebounced(search);

  const setParam = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value); else next.delete(key);
    if (key !== "page") next.delete("page");
    setParams(next, { replace: true });
  };
  useEffect(() => { if ((params.get("q") ?? "") !== q) setParam("q", q); }, [q]); // eslint-disable-line react-hooks/exhaustive-deps

  const reviewStatus: ReviewStatus | undefined =
    status === "pending" ? "pending_review" : status === "all" ? undefined : (status as ReviewStatus);
  const list = useFindings({
    review_status: reviewStatus, severity: (severity || undefined) as Severity | undefined,
    regulator: regulator || undefined, document_id: document ? Number(document) : undefined,
    q: q || undefined, limit: PAGE, offset: (page - 1) * PAGE,
  });
  const pendingTotal = useFindings({ review_status: "pending_review", limit: 1 }).data?.total ?? 0;
  const docs = useDocuments({ limit: 100 });

  const items = list.data?.items ?? [];
  const selectedId = findingId ? Number(findingId) : items[0]?.id ?? null;
  const qs = params.toString() ? `?${params.toString()}` : "";
  const open = (id: number) => navigate(`/review/${id}${qs}`);

  return (
    <>
      <PageHead eyebrow="HUMAN REVIEW" title="Review Queue" description="Validate every AI finding against the source before it becomes an action.">
        <div className="review-count"><b>{pendingTotal}</b><span>pending decisions</span></div>
      </PageHead>

      <div className="filters">
        <select value={status} onChange={(e) => setParam("status", e.target.value === "pending" ? "" : e.target.value)} aria-label="Review status">
          {STATUS_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}</select>
        <select value={severity} onChange={(e) => setParam("severity", e.target.value)} aria-label="Severity">
          <option value="">All severities</option>{SEVERITIES.map((s) => <option key={s} value={s}>{severityLabel(s)}</option>)}</select>
        <select value={regulator} onChange={(e) => setParam("regulator", e.target.value)} aria-label="Regulator">
          <option value="">All regulators</option>{["RBI", "SEBI", "IRDAI", "MeitY"].map((r) => <option key={r}>{r}</option>)}</select>
        <select value={document} onChange={(e) => setParam("document", e.target.value)} aria-label="Circular">
          <option value="">All circulars</option>
          {(docs.data?.items ?? []).map((d) => <option key={d.id} value={d.id}>{d.code} · {d.title.slice(0, 40)}</option>)}</select>
        <input type="search" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search findings…" aria-label="Search findings" />
      </div>

      {list.isPending ? <Loading label="Loading review queue…" /> : list.isError ? <ErrorBox error={list.error} onRetry={() => list.refetch()} /> :
        list.data.total === 0 && !findingId ? (
          <Empty title={status === "pending" ? "All caught up 🎉" : "Nothing here"}
                 text={status === "pending" ? "There are no findings waiting for your decision." : "No findings match these filters."}>
            {status !== "pending" || severity || regulator || document || q
              ? <button className="secondary" onClick={() => { setSearch(""); setParams({}, { replace: true }); }}>Clear filters</button>
              : <button className="secondary" onClick={() => setParam("status", "all")}>Show all findings</button>}
          </Empty>
        ) : (
          <div className="review-layout">
            <aside className="finding-list">
              {items.map((f) => <FindingCard key={f.id} f={f} active={f.id === selectedId} onClick={() => open(f.id)} />)}
              <Pagination compact page={page} pageSize={PAGE} total={list.data.total} onChange={(p) => setParam("page", String(p))} />
            </aside>
            {selectedId
              ? <ReviewPanel id={selectedId} queue={items} onDone={(next) => navigate(next ? `/review/${next}${qs}` : `/review${qs}`)} />
              : <Empty title="Select a finding" />}
          </div>
        )}
    </>
  );
}

function FindingCard({ f, active, onClick }: { f: FindingListItem; active: boolean; onClick: () => void }) {
  return (
    <button className={`${active ? "active" : ""} sev-${f.severity}`} onClick={onClick} aria-current={active || undefined}>
      <div><SeverityPill severity={f.severity} /><small>{f.code}</small></div>
      <h3>{f.requirement}</h3>
      <p>{f.document.regulator} · {f.document.title.length > 46 ? f.document.title.slice(0, 46) + "…" : f.document.title} · § {f.clause_ref}</p>
      <div>
        {f.review_status === "pending_review" ? <Pill tone="ai">AI</Pill> : <Pill tone={reviewTone[f.review_status]}>{reviewLabel[f.review_status]}</Pill>}
        <span>{pct(f.confidence)} confidence</span>
        {!f.citation_verified && <span title="Citation unverified">⚠</span>}
        <Icon name="chevron" />
      </div>
    </button>
  );
}

type ActionForm = { id: number; title: string; owner_id: number | null; due_date: string; policy_proposed_text: string };
type Form = { severity: Severity; coverage: Coverage; rationale: string; actions: ActionForm[] };

const toForm = (d: FindingDetail): Form => ({
  severity: d.severity, coverage: d.coverage, rationale: d.rationale,
  actions: d.actions.map((a) => ({ id: a.id, title: a.title, owner_id: a.owner?.id ?? null, due_date: a.due_date ?? "",
                                   policy_proposed_text: a.policy_proposed_text })),
});

/** Only send fields the officer actually changed. */
function diffEdits(d: FindingDetail, f: Form): FindingEdits {
  const edits: FindingEdits = { actions: [] };
  if (f.severity !== d.severity) edits.severity = f.severity;
  if (f.coverage !== d.coverage) edits.coverage = f.coverage;
  if (f.rationale.trim() !== d.rationale.trim()) edits.rationale = f.rationale.trim();
  for (const a of f.actions) {
    const orig = d.actions.find((x) => x.id === a.id)!;
    const e: NonNullable<FindingEdits["actions"]>[number] = { id: a.id };
    if (a.title.trim() !== orig.title) e.title = a.title.trim();
    if (a.owner_id !== (orig.owner?.id ?? null) && a.owner_id != null) e.owner_id = a.owner_id;
    if (a.due_date && a.due_date !== (orig.due_date ?? "")) e.due_date = a.due_date;
    if (a.policy_proposed_text !== orig.policy_proposed_text) e.policy_proposed_text = a.policy_proposed_text;
    if (Object.keys(e).length > 1) edits.actions!.push(e);
  }
  return edits;
}

function ReviewPanel({ id, queue, onDone }: { id: number; queue: FindingListItem[]; onDone: (nextId: number | null) => void }) {
  const finding = useFinding(id);
  const { user, isOfficer, users } = useSession();
  const review = useReview();
  const notify = useToast();
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState<Form | null>(null);
  const [comment, setComment] = useState("");
  const [commentError, setCommentError] = useState(false);
  const [showClause, setShowClause] = useState(false);
  const assignable = useMemo(() => users.filter((u) => u.role === "owner" || u.role === "officer"), [users]);

  useEffect(() => { setEditing(false); setForm(null); setComment(""); setCommentError(false); setShowClause(false); }, [id]);

  if (finding.isPending) return <section className="review-panel"><Loading label="Loading finding…" /></section>;
  if (finding.isError) return <section className="review-panel" style={{ padding: 16 }}><ErrorBox error={finding.error} onRetry={() => finding.refetch()} /></section>;
  const d = finding.data;
  const pending = d.review_status === "pending_review";
  const nextPending = queue.find((f) => f.id !== d.id && f.review_status === "pending_review")?.id ?? null;

  const decide = (decision: "approve" | "edit" | "reject") => {
    if (!user) return;
    if (decision === "reject" && !comment.trim()) { setCommentError(true); return; }
    let edits: FindingEdits | undefined;
    if (decision === "edit") {
      edits = diffEdits(d, form!);
      const changed = Object.keys(edits).length > 1 || (edits.actions?.length ?? 0) > 0;
      if (!changed) { notify("No changes made — use Approve instead.", "error"); return; }
    }
    review.mutate({ id: d.id, body: { decision, reviewer_id: user.id, comment: comment.trim(), edits } }, {
      onSuccess: (r) => {
        const owners = [...new Set(r.actions.filter((a) => a.status === "open").map((a) => a.owner?.name).filter(Boolean))];
        const n = r.actions.filter((a) => a.status === "open").length;
        notify(decision === "reject"
          ? `Finding ${r.code} rejected — ${r.actions.length} draft action${r.actions.length === 1 ? "" : "s"} cancelled. Logged to audit trail.`
          : `Finding ${r.code} ${decision === "edit" ? "edited & approved" : "approved"} — ${n} action item${n === 1 ? "" : "s"} sent to ${owners.join(", ") || "owners"}. Logged to audit trail.`);
        setEditing(false);
        onDone(nextPending);
      },
      onError: (e) => notify(e.message, "error"),
    });
  };

  const setAction = (aid: number, patch: Partial<ActionForm>) =>
    setForm((f) => f && { ...f, actions: f.actions.map((a) => (a.id === aid ? { ...a, ...patch } : a)) });
  const ai = d.original_ai_output as { coverage?: string; severity?: string };

  return (
    <section className="review-panel" aria-label={`Finding ${d.code}`}>
      <div className="review-top">
        <div><span>FINDING {d.code} · {d.obligation_code}</span><h2>{d.requirement}</h2></div>
        <SeverityPill severity={editing && form ? form.severity : d.severity} upper />
      </div>

      <ReviewSection n="01" title="Regulatory source">
        <div className="source-line">
          <div><Pill tone={regulatorTone(d.document.regulator)}>{d.document.regulator}</Pill>
            <Link to={`/circulars/${d.document.id}`}><b>{d.document.title}</b></Link></div>
          <Citation quote={d.clause.text}>§ {d.clause_ref}</Citation>
        </div>
        <blockquote className="source-quote">“{d.obligation.quote}”</blockquote>
        <div className="ai-meta">
          <Pill tone={d.citation_verified ? "success" : "warning"}>
            {d.citation_verified ? "✓ Citation verified — quote found in clause " + d.clause_ref : "⚠ Citation unverified — quote not found in the circular; confidence capped"}</Pill>
          {d.clause.text && <button className="text-btn" onClick={() => setShowClause(!showClause)}>{showClause ? "Hide" : "Show"} full clause</button>}
        </div>
        {showClause && <blockquote className="source-quote pre-wrap">{d.clause.text}</blockquote>}
      </ReviewSection>

      <ReviewSection n="02" title="Extracted obligation">
        <div className="facts">
          <div><small>WHAT</small><b>{d.obligation.requirement}</b></div>
          <div><small>WHO</small><b>{d.obligation.actor}</b></div>
          <div><small>BY WHEN</small><b>{d.obligation.deadline_text || "—"}</b></div>
          <div><small>DUE DATE</small><b>{fmtDate(d.obligation.due_date)}</b></div>
        </div>
        <AiMeta confidence={d.obligation.confidence} clause={d.clause_ref} verified={d.citation_verified} quote={d.obligation.quote} status={d.review_status} />
      </ReviewSection>

      <ReviewSection n="03" title="Mapping">
        <div className="mapping">
          <div className="mapping-list" style={{ border: 0, padding: 0 }}>
            {d.policies.length ? d.policies.map((p) => (
              <div key={p.id} style={{ border: "1px solid #dde3ea", borderRadius: 7, padding: 11 }}>
                <span>POLICY MATCH</span><h3>{p.ref} {p.section_title}</h3>
                <p>{p.text.length > 180 ? p.text.slice(0, 180) + "…" : p.text}</p>
                <small>{p.title} · Owner: {p.owner?.name ?? "—"}</small></div>))
              : <div className="none" style={{ border: "1px dashed #dde3ea", borderRadius: 7, padding: 11 }}><span>POLICY MATCH</span><p>No approved policy section addresses this obligation.</p></div>}
          </div>
          <Icon name="arrow" />
          <div className="mapping-list" style={{ border: 0, padding: 0 }}>
            {d.controls.length ? d.controls.map((c) => (
              <div key={c.id} style={{ border: "1px solid #dde3ea", borderRadius: 7, padding: 11 }}>
                <span>CONTROL MATCH</span><h3>{c.code} {c.name}</h3>
                <p>Owner: {c.owner?.name ?? "—"} · System: {c.system} · {c.frequency}</p>
                <small>{c.description}</small></div>))
              : <div className="none" style={{ border: "1px dashed #dde3ea", borderRadius: 7, padding: 11 }}><span>CONTROL MATCH</span><p>No control in the register covers this obligation.</p></div>}
          </div>
        </div>
      </ReviewSection>

      <ReviewSection n="04" title="Gap analysis">
        {editing && form ? (
          <div className="edit-grid">
            <label>Severity<select value={form.severity} onChange={(e) => setForm({ ...form, severity: e.target.value as Severity })}>
              {SEVERITIES.map((s) => <option key={s} value={s}>{severityLabel(s)}</option>)}</select></label>
            <label>Coverage<select value={form.coverage} onChange={(e) => setForm({ ...form, coverage: e.target.value as Coverage })}>
              {COVERAGES.map((c) => <option key={c} value={c}>{coverageLabel(c)}</option>)}</select></label>
            <label className="full">Rationale<textarea value={form.rationale} onChange={(e) => setForm({ ...form, rationale: e.target.value })} /></label>
          </div>
        ) : (
          <div className="gap-box" style={d.coverage === "covered" ? { borderColor: "#bfe5d2", background: "#f7fdf9" } : undefined}>
            <div className="ai-meta"><Pill tone={d.coverage}>{coverageLabel(d.coverage).toUpperCase()}</Pill>
              <SeverityPill severity={d.severity} upper /><Pill>{pct(d.confidence)} confidence</Pill></div>
            <p>{d.rationale}</p>
            {(ai.severity && ai.severity !== d.severity) || (ai.coverage && ai.coverage !== d.coverage) ? (
              <p className="ai-original">AI originally proposed: {ai.coverage} · {ai.severity}
                {pending ? " (adjusted by the severity rubric)" : " (changed by rubric or officer)"}</p>) : null}
          </div>
        )}
      </ReviewSection>

      <ReviewSection n="05" title="AI-drafted actions">
        {d.actions.length === 0 ? <p className="muted">No action needed — the obligation is already covered by existing policy and controls.</p> :
          d.actions.map((a) => {
            const fa = form?.actions.find((x) => x.id === a.id);
            return (
              <div key={a.id}>
                <div className="action-draft">
                  <div className="draft-head"><Pill tone="ai"><Icon name="spark" size={12} /> AI draft · {a.code}</Pill>
                    <Pill tone={a.status === "draft" ? "pending" : a.status === "cancelled" ? "critical" : "success"}>
                      {a.status === "draft" ? "Pending officer review" : actionLabel[a.status]}</Pill></div>
                  {editing && fa ? (
                    <div className="edit-grid" style={{ marginTop: 10 }}>
                      <label className="full">Action title<input value={fa.title} onChange={(e) => setAction(a.id, { title: e.target.value })} /></label>
                      <label>Owner<select value={fa.owner_id ?? ""} onChange={(e) => setAction(a.id, { owner_id: Number(e.target.value) })}>
                        {assignable.map((u) => <option key={u.id} value={u.id}>{u.name} — {u.department}</option>)}</select></label>
                      <label>Due date<input type="date" value={fa.due_date} onChange={(e) => setAction(a.id, { due_date: e.target.value })} /></label>
                    </div>
                  ) : (
                    <>
                      <h3>{a.title}</h3>
                      <div className="draft-details">
                        <span><small>OWNER</small><b><Avatar name={a.owner?.name} small />{a.owner?.name ?? "Unassigned"}</b></span>
                        <span><small>DUE DATE</small><b className={a.is_overdue ? "danger-text" : ""}>{fmtDate(a.due_date)}</b></span>
                      </div>
                    </>
                  )}
                  <p>{a.description}</p>
                </div>
                {a.policy_code && (
                  <div className="redline">
                    <span>PROPOSED POLICY UPDATE · {a.policy_code}</span>
                    {editing && fa
                      ? <textarea value={fa.policy_proposed_text} onChange={(e) => setAction(a.id, { policy_proposed_text: e.target.value })} />
                      : a.policy_proposed_text ? <Redline before={a.policy_current_text} after={a.policy_proposed_text} />
                        : <p className="muted">No policy wording change proposed.</p>}
                  </div>
                )}
              </div>
            );
          })}
      </ReviewSection>

      {pending ? (
        isOfficer ? (
          <div className="decision-bar">
            <div className="reviewer"><Avatar name={user?.name} /><span><small>REVIEWER</small><b>{user?.name}</b></span></div>
            <label className={commentError ? "invalid" : ""}>
              <input placeholder="Add review comment (required for reject)…" value={comment} aria-label="Review comment"
                     onChange={(e) => { setComment(e.target.value); setCommentError(false); }} maxLength={2000} />
              {commentError && <small>Comment is required to reject</small>}
            </label>
            {editing ? (
              <>
                <button className="secondary" onClick={() => { setEditing(false); setForm(null); }} disabled={review.isPending}>Cancel</button>
                <button className="primary" onClick={() => decide("edit")} disabled={review.isPending}>Save &amp; Approve</button>
              </>
            ) : (
              <>
                <button className="reject" onClick={() => decide("reject")} disabled={review.isPending}>Reject</button>
                <button className="secondary" onClick={() => { setForm(toForm(d)); setEditing(true); }} disabled={review.isPending}>Edit &amp; Approve</button>
                <button className="primary" onClick={() => decide("approve")} disabled={review.isPending}>
                  {review.isPending ? <span className="spinner small" /> : null} Approve</button>
              </>
            )}
          </div>
        ) : <div className="decision-done"><Icon name="shield" /> Only a compliance officer can approve, edit or reject findings. Switch role to <b>Compliance Officer</b> to review.</div>
      ) : (
        <div className="decision-done">
          <Pill tone={reviewTone[d.review_status]}>{reviewLabel[d.review_status]}</Pill>
          <span>by <b>{d.reviewer?.name ?? "—"}</b> on {fmtDateTime(d.reviewed_at)}</span>
          {d.reviewer_comment && <span className="muted">“{d.reviewer_comment}”</span>}
          <Link className="text-btn" to={`/audit?q=${d.code}`}>View audit trail <Icon name="arrow" size={12} /></Link>
        </div>
      )}
    </section>
  );
}
