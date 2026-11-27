import { useMemo } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useControls, useDocuments, useFindings, usePolicies } from "@/api/hooks";
import { Empty, Loading, PageHead, Pill, SeverityPill } from "@/components/ui";
import { regulatorTone, reviewLabel } from "@/lib/format";

/** Global search from the header: findings, circulars, policies and controls. */
export default function Search() {
  const [params] = useSearchParams();
  const q = (params.get("q") ?? "").trim();
  const findings = useFindings({ q, limit: 8 }, !!q);
  const docs = useDocuments({ q, limit: 5 });
  const policies = usePolicies();
  const controls = useControls();
  const n = q.toLowerCase();

  const policyHits = useMemo(() => (policies.data ?? []).flatMap((p) => p.sections
    .filter((s) => `${p.code} ${p.title} ${s.section_title} ${s.text}`.toLowerCase().includes(n))
    .map((s) => ({ p, s }))).slice(0, 6), [policies.data, n]);
  const controlHits = useMemo(() => (controls.data ?? [])
    .filter((c) => `${c.code} ${c.name} ${c.description} ${c.system}`.toLowerCase().includes(n)).slice(0, 6), [controls.data, n]);

  if (!q) return <Empty icon="?" title="Type something to search" />;
  const loading = findings.isPending || docs.isPending || policies.isPending || controls.isPending;
  const none = !loading && !findings.data?.total && !docs.data?.total && !policyHits.length && !controlHits.length;

  return (
    <>
      <PageHead eyebrow="SEARCH" title={`Results for “${q}”`} />
      {loading && <Loading />}
      {none && <Empty icon="∅" title="No results" text="Try another word, a code such as F-012 or CTRL-IT-014, or a regulator name." />}
      {!!findings.data?.total && (
        <section className="card result-group"><div className="card-head"><h2>Findings ({findings.data.total})</h2>
          <Link className="text-btn" to={`/review?status=all&q=${encodeURIComponent(q)}`}>Open in Review Queue →</Link></div>
          {findings.data.items.map((f) => (
            <Link key={f.id} className="result-row" to={`/review/${f.id}?status=all`}>
              <SeverityPill severity={f.severity} /><b>{f.code}</b><span>{f.requirement}</span>
              <Pill tone="pending">{reviewLabel[f.review_status]}</Pill></Link>))}
        </section>)}
      {!!docs.data?.total && (
        <section className="card result-group"><div className="card-head"><h2>Circulars ({docs.data.total})</h2></div>
          {docs.data.items.map((d) => (
            <Link key={d.id} className="result-row" to={`/circulars/${d.id}`}>
              <Pill tone={regulatorTone(d.regulator)}>{d.regulator}</Pill><b>{d.code}</b><span>{d.title}</span></Link>))}
        </section>)}
      {policyHits.length > 0 && (
        <section className="card result-group"><div className="card-head"><h2>Policy sections ({policyHits.length})</h2></div>
          {policyHits.map(({ p, s }) => (
            <Link key={s.id} className="result-row" to="/policies">
              <Pill tone={p.approved ? "success" : "warning"}>{p.approved ? "Approved" : "Draft"}</Pill>
              <b>{p.code} §{s.section_ref}</b><span>{p.title} — {s.section_title}</span></Link>))}
        </section>)}
      {controlHits.length > 0 && (
        <section className="card result-group"><div className="card-head"><h2>Controls ({controlHits.length})</h2></div>
          {controlHits.map((c) => (
            <Link key={c.id} className="result-row" to="/policies"><b>{c.code}</b><span>{c.name} · {c.owner?.name}</span></Link>))}
        </section>)}
    </>
  );
}
