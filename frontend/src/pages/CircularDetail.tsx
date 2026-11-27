import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { downloadUrl } from "@/api/client";
import { useAnalyze, useDocument, usePipeline } from "@/api/hooks";
import PipelineSteps from "@/components/PipelineSteps";
import { AiMeta, Empty, ErrorBox, Icon, Loading, PageHead, Pill } from "@/components/ui";
import { useSession } from "@/context/session";
import { useToast } from "@/context/toast";
import { coverageLabel, fmtDate } from "@/lib/format";
import { statusPill } from "./Circulars";

export default function CircularDetail() {
  const id = Number(useParams().id);
  const navigate = useNavigate();
  const notify = useToast();
  const { isOfficer } = useSession();
  const doc = useDocument(Number.isFinite(id) ? id : null);
  const analysing = doc.data?.status === "analysing";
  const pipeline = usePipeline(analysing ? id : null);
  const analyze = useAnalyze();
  const [selected, setSelected] = useState<number | null>(null);

  if (doc.isPending) return <Loading label="Loading circular…" />;
  if (doc.isError) return <><button className="back" onClick={() => navigate("/circulars")}>← Back to circulars</button><ErrorBox error={doc.error} /></>;
  const d = doc.data;

  const obligationClauses = new Set(d.obligations.map((o) => o.clause_id));
  const pendingReviewed = d.obligations.some((o) => o.finding && o.finding.review_status !== "pending_review");
  const canAnalyse = isOfficer && !analysing && !pendingReviewed;

  const run = () => analyze.mutate(d.id, {
    onSuccess: () => notify(`Analysis started for ${d.code}.`),
    onError: (e) => notify(e.message, "error"),
  });

  const jump = (obId: number, clauseId: number | null) => {
    setSelected(obId);
    if (clauseId) document.getElementById(`clause-${clauseId}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
  };
  const selectedClause = d.obligations.find((o) => o.id === selected)?.clause_id;

  return (
    <>
      <button className="back" onClick={() => navigate("/circulars")}>← Back to circulars</button>
      <PageHead eyebrow={`${d.regulator} · ${d.code}`} title={d.title}
                description={<>{d.ref_no && <>{d.ref_no} · </>}Issued {fmtDate(d.issue_date)} · {d.page_count || "–"} page{d.page_count === 1 ? "" : "s"} · {d.clause_count} clauses · {d.source_type === "url" ? <a href={d.source} target="_blank" rel="noreferrer" className="text-btn" style={{ display: "inline" }}>source URL</a> : d.source}</>}>
        {d.is_sample && <Pill tone="sample">SAMPLE — FOR DEMO ONLY</Pill>}
        {statusPill(d)}
        {d.source_type === "pdf" && <a className="secondary" href={downloadUrl.documentPdf(d.id)} target="_blank" rel="noreferrer"><Icon name="download" /> PDF</a>}
        {canAnalyse && <button className="primary" onClick={run} disabled={analyze.isPending}>
          <Icon name="spark" /> {d.status === "ingested" ? "Analyse" : "Re-run analysis"}</button>}
      </PageHead>

      {(analysing || d.status === "error") && (
        <section className="card pipeline" style={{ marginBottom: 16, maxWidth: "none" }}>
          <div className="pipeline-title"><span className="agent-orb"><Icon name="spark" /></span>
            <div><small>COMPLYX AGENT PIPELINE</small><h2>{analysing ? "Analysing circular…" : "Analysis stopped"}</h2>
              <p>{analysing ? "This page updates automatically." : "Fix the problem below and re-run the analysis."}</p></div></div>
          <PipelineSteps steps={(analysing ? pipeline.data : undefined) ?? d.pipeline} />
        </section>
      )}

      <div className="circular-detail">
        <div>
          <section className="card summary">
            <div className="card-head"><div><h2>Plain-language summary</h2>
              <p><Pill tone="ai"><Icon name="spark" size={12} /> AI generated</Pill> Verify against the source clauses</p></div></div>
            {d.summary.length ? <ul>{d.summary.map((s, i) => <li key={i}>{s}</li>)}</ul>
              : <p className="muted" style={{ padding: "14px 18px" }}>Not analysed yet.</p>}
          </section>
          <section className="card clauses">
            <div className="card-head"><div><h2>Source circular</h2><p>Clauses that produced obligations are highlighted</p></div></div>
            {d.clauses.map((c) => {
              const [heading, ...rest] = c.text.split("\n");
              const hasBody = rest.length > 0;
              return (
                <div id={`clause-${c.id}`} key={c.id}
                     className={`clause ${obligationClauses.has(c.id) ? "highlight" : ""} ${selectedClause === c.id ? "selected" : ""}`}>
                  <b>{c.clause_ref === "preamble" ? "¶" : c.clause_ref}</b>
                  <div>{hasBody ? <><h3>{heading}</h3><p>{rest.join(" ")}</p></> : <p>{heading}</p>}</div>
                  {obligationClauses.has(c.id) && <Pill tone="ai">AI obligation</Pill>}
                </div>
              );
            })}
          </section>
        </div>

        <aside className="obligations">
          <div className="ob-head"><h2>Extracted obligations</h2>
            <p>{d.obligation_count} found{d.pending_review_count ? ` · ${d.pending_review_count} awaiting officer review` : ""}</p></div>
          {d.obligations.length === 0
            ? <Empty icon="…" title="No obligations yet" text={d.status === "ingested" ? "Run the analysis to extract obligations." : "None extracted."} />
            : d.obligations.map((o) => (
              <div key={o.id} role="button" tabIndex={0} className={`obligation-card ${selected === o.id ? "selected" : ""}`}
                   onClick={() => jump(o.id, o.clause_id)} onKeyDown={(e) => e.key === "Enter" && jump(o.id, o.clause_id)}>
                <span className="jump">View source clause ↑</span>
                <small className="muted">{o.code}</small>
                <h3>{o.requirement}</h3>
                <dl><dt>WHO</dt><dd>{o.actor}</dd><dt>BY WHEN</dt><dd>{o.deadline_text || "—"}</dd>
                  <dt>DUE</dt><dd>{fmtDate(o.due_date)}</dd></dl>
                <blockquote>“{o.quote}”</blockquote>
                <AiMeta confidence={o.confidence} clause={o.clause_ref} verified={o.citation_verified} quote={o.quote}
                        status={o.finding?.review_status} />
                {o.finding && (
                  <div className="ob-footer">
                    <span style={{ display: "flex", gap: 5 }}>
                      <Pill tone={o.finding.coverage}>{coverageLabel(o.finding.coverage)}</Pill>
                      <Pill tone={o.finding.severity}>{o.finding.severity}</Pill></span>
                    <Link to={`/review/${o.finding.id}`} onClick={(e) => e.stopPropagation()}>
                      {o.finding.review_status === "pending_review" ? "Review finding" : "View finding"} <Icon name="arrow" size={12} /></Link>
                  </div>)}
              </div>))}
        </aside>
      </div>
    </>
  );
}
