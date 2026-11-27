import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { downloadPath, type AuditEntry } from "@/api/client";
import { useAudit } from "@/api/hooks";
import { Avatar, DownloadButton, Empty, ErrorBox, Icon, Loading, PageHead, Pagination, Pill } from "@/components/ui";
import { fmtDateTime } from "@/lib/format";
import { useDebounced } from "@/lib/hooks";

const PAGE = 15;
const ACTIONS = ["ingested", "extracted", "summarised", "citations_checked", "mapped", "drafted", "analysis_failed",
                 "approved", "edited", "rejected", "assigned", "cancelled", "status_changed", "answered", "escalated"];
const pretty = (a: string) => a.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
const tone = (a: string) => (a === "approved" || a === "assigned" ? "success" : a === "rejected" || a === "cancelled" || a === "analysis_failed" ? "critical" : a === "edited" ? "warning" : "neutral");

function summary(e: AuditEntry): string {
  if (e.comment) return e.comment;
  const a = e.after ?? {};
  if (e.before && e.after) return Object.keys(a).map((k) => `${k}: ${String(e.before?.[k] ?? "—")} → ${String(a[k])}`).join("; ");
  for (const k of ["requirement", "title", "coverage", "question", "summary", "clauses"]) if (k in a) return `${k}: ${String(a[k])}`;
  return "";
}

export default function AuditTrail() {
  const [params, setParams] = useSearchParams();
  const [search, setSearch] = useState(params.get("q") ?? "");
  const [expanded, setExpanded] = useState<number | null>(null);
  const q = useDebounced(search);
  const actor = params.get("actor") ?? "";
  const action = params.get("action") ?? "";
  const from = params.get("from") ?? "";
  const to = params.get("to") ?? "";
  const page = Number(params.get("page") ?? 1);

  const set = (k: string, v: string) => {
    const next = new URLSearchParams(params);
    if (v) next.set(k, v); else next.delete(k);
    if (k !== "page") next.delete("page");
    setParams(next, { replace: true });
  };
  useEffect(() => { if ((params.get("q") ?? "") !== q) set("q", q); }, [q]); // eslint-disable-line react-hooks/exhaustive-deps

  const filters = {
    actor_type: (actor || undefined) as "ai" | "human" | undefined, action: action || undefined,
    date_from: from || undefined, date_to: to || undefined, q: q || undefined,
  };
  const audit = useAudit({ ...filters, limit: PAGE, offset: (page - 1) * PAGE });
  const exportQuery = new URLSearchParams(Object.entries(filters).filter(([, v]) => v) as [string, string][]).toString();

  return (
    <>
      <PageHead eyebrow="IMMUTABLE ACTIVITY LOG" title="Audit Trail" description="Complete lineage of AI and human decisions. Entries can never be edited or deleted.">
        <DownloadButton path={downloadPath.auditCsv(exportQuery)} filename="complyx-audit-trail.csv">Export CSV</DownloadButton>
      </PageHead>
      <div className="filters">
        <select value={actor} onChange={(e) => set("actor", e.target.value)} aria-label="Actor type">
          <option value="">All actors</option><option value="ai">AI agents</option><option value="human">Humans</option></select>
        <select value={action} onChange={(e) => set("action", e.target.value)} aria-label="Action">
          <option value="">All actions</option>{ACTIONS.map((a) => <option key={a} value={a}>{pretty(a)}</option>)}</select>
        <input type="date" value={from} onChange={(e) => set("from", e.target.value)} aria-label="From date" />
        <input type="date" value={to} onChange={(e) => set("to", e.target.value)} aria-label="To date" />
        <input type="search" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search entity, actor, comment…" aria-label="Search audit trail" />
      </div>

      <section className="card audit-card">
        {audit.isPending ? <Loading label="Loading audit trail…" /> : audit.isError ? <div style={{ padding: 14 }}><ErrorBox error={audit.error} onRetry={() => audit.refetch()} /></div> :
          audit.data.total === 0 ? <Empty icon="∅" title="No audit entries match" text="Try different filters." /> : (
            <>
              <div className="audit-head"><span>Timestamp</span><span>Actor</span><span>Action</span><span>Entity</span><span>Change / comment</span><span /></div>
              {audit.data.items.map((e) => (
                <div className="audit-group" key={e.id}>
                  <button className="audit-row" onClick={() => setExpanded(expanded === e.id ? null : e.id)} aria-expanded={expanded === e.id}>
                    <span>{fmtDateTime(e.ts)}</span>
                    <span>{e.actor_type === "ai" ? <Pill tone="ai"><Icon name="spark" size={11} />AI · {e.actor_name}</Pill> : <><Avatar name={e.actor_name} small />{e.actor_name}</>}</span>
                    <span><Pill tone={tone(e.action)}>{pretty(e.action)}</Pill></span>
                    <b>{e.entity_type} {e.entity_code}</b>
                    <span title={summary(e)}>{summary(e)}</span>
                    <Icon name="chevron" />
                  </button>
                  {expanded === e.id && (
                    <div className="audit-diff">
                      <small>ENTRY #{e.id} · {e.ts}</small>
                      <div className="diff-cols">
                        <div><small>BEFORE</small><pre>{e.before ? JSON.stringify(e.before, null, 2) : "—"}</pre></div>
                        <div><small>AFTER</small><pre>{e.after ? JSON.stringify(e.after, null, 2) : "—"}</pre></div>
                      </div>
                      {e.comment && <div className="comment">Comment: {e.comment}</div>}
                    </div>
                  )}
                </div>
              ))}
              <Pagination page={page} pageSize={PAGE} total={audit.data.total} onChange={(p) => set("page", String(p))} />
            </>
          )}
      </section>
    </>
  );
}
