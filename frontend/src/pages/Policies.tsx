import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useControls, usePolicies, useTraceability } from "@/api/hooks";
import { Citation, Drawer, Empty, ErrorBox, Icon, Loading, PageHead, Pagination, Pill } from "@/components/ui";
import { coverageLabel, regulatorTone, reviewLabel } from "@/lib/format";

const PAGE = 8;

export default function Policies() {
  const [tab, setTab] = useState<"policies" | "controls">("policies");
  const [selected, setSelected] = useState<string | null>(null);
  const policies = usePolicies();

  return (
    <>
      <PageHead eyebrow="CONTROL ENVIRONMENT" title="Policies & Controls" description="Trace regulatory obligations to approved policy and operational controls." />
      <div className="tabs standalone" role="tablist">
        <button role="tab" aria-selected={tab === "policies"} className={tab === "policies" ? "active" : ""} onClick={() => setTab("policies")}>Policy Handbook</button>
        <button role="tab" aria-selected={tab === "controls"} className={tab === "controls" ? "active" : ""} onClick={() => setTab("controls")}>Control Register</button>
      </div>
      {tab === "policies" ? (
        policies.isPending ? <Loading /> : policies.isError ? <ErrorBox error={policies.error} onRetry={() => policies.refetch()} /> :
          policies.data.length === 0 ? <Empty icon="!" title="No policies loaded" text="Load the reference data from the Dashboard." /> : (
            <div className="policy-grid">
              {policies.data.map((p) => (
                <button className="policy-card" key={p.code} onClick={() => setSelected(p.code)}>
                  <div><span className="policy-icon"><Icon name="file" /></span>
                    <Pill tone={p.approved ? "success" : "warning"}>{p.approved ? "Approved" : "Draft — not in force"}</Pill></div>
                  <small>{p.code}</small><h3>{p.title}</h3>
                  <p>Owner: {p.owner?.name ?? "—"} · Version {p.version} · {p.sections.length} section{p.sections.length === 1 ? "" : "s"}</p>
                  <div><span><b>{p.linked_findings}</b> linked obligation{p.linked_findings === 1 ? "" : "s"}</span><Icon name="chevron" /></div>
                </button>
              ))}
            </div>)
      ) : <ControlRegister />}

      {selected && policies.data && <PolicyDrawer code={selected} onClose={() => setSelected(null)}
                                                  policy={policies.data.find((p) => p.code === selected)!} />}
    </>
  );
}

function PolicyDrawer({ code, policy, onClose }: { code: string; policy: NonNullable<ReturnType<typeof usePolicies>["data"]>[number]; onClose: () => void }) {
  const trace = useTraceability(code);
  return (
    <Drawer onClose={onClose}>
      <Pill tone={policy.approved ? "success" : "warning"}>{policy.approved ? "Approved" : "Draft"}</Pill>
      <small>POLICY {code} · v{policy.version} · Owner {policy.owner?.name ?? "—"}</small>
      <h2>{policy.title}</h2>
      {!policy.approved && <p className="notice warn">Draft policy — not used for compliance mapping or employee answers until approved.</p>}
      <p>Reverse traceability from internal requirements to the regulatory clauses that depend on them.</p>
      {policy.sections.map((s) => {
        const ts = trace.data?.sections.find((x) => x.section_ref === s.section_ref);
        return (
          <div key={s.id}>
            <div className="section-block"><h4>§ {s.section_ref} {s.section_title}</h4><p>{s.text}</p></div>
            {trace.isPending ? <Loading label="Loading traceability…" /> : ts && ts.findings.length > 0 && (
              <>
                <h3>Mapped regulatory clauses · § {s.section_ref}</h3>
                {ts.findings.map((f) => (
                  <div className="trace" key={f.finding_id}>
                    <div><span style={{ display: "flex", gap: 6 }}><Pill tone={regulatorTone(f.document.regulator)}>{f.document.regulator}</Pill>
                      <Citation quote={f.quote}>{f.document.code} § {f.clause_ref}</Citation></span>
                      <Link to={`/review/${f.finding_id}`}>{f.finding_code} →</Link></div>
                    <b>{f.requirement}</b>
                    <span>{coverageLabel(f.coverage)} · {f.severity} · {reviewLabel[f.review_status]}</span>
                  </div>))}
              </>
            )}
          </div>
        );
      })}
    </Drawer>
  );
}

function ControlRegister() {
  const controls = useControls();
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  useEffect(() => { setPage(1); }, [search]);
  const filtered = useMemo(() => {
    const n = search.trim().toLowerCase();
    return (controls.data ?? []).filter((c) => !n || `${c.code} ${c.name} ${c.description} ${c.owner?.name} ${c.system} ${c.policy_code}`.toLowerCase().includes(n));
  }, [controls.data, search]);

  if (controls.isPending) return <Loading />;
  if (controls.isError) return <ErrorBox error={controls.error} onRetry={() => controls.refetch()} />;
  return (
    <section className="card">
      <div className="table-tools"><div className="search small"><Icon name="search" />
        <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search controls…" aria-label="Search controls" /></div></div>
      {filtered.length === 0 ? <Empty icon="?" title="No controls match" /> : (
        <>
          <div className="table-wrap"><table>
            <thead><tr><th>Control ID</th><th>Name &amp; description</th><th>Owner</th><th>System</th><th>Frequency</th><th>Linked policy</th><th>Linked findings</th></tr></thead>
            <tbody>{filtered.slice((page - 1) * PAGE, page * PAGE).map((c) => (
              <tr key={c.id} style={{ cursor: "default" }}>
                <td><b>{c.code}</b></td>
                <td><b>{c.name}</b><br /><small className="muted">{c.description}</small></td>
                <td>{c.owner?.name ?? "—"}</td><td>{c.system}</td><td>{c.frequency}</td><td>{c.policy_code}</td>
                <td>{c.linked_findings ? <Pill tone="reg">{c.linked_findings}</Pill> : <span className="muted">0</span>}</td>
              </tr>))}
            </tbody></table></div>
          <Pagination page={page} pageSize={PAGE} total={filtered.length} onChange={setPage} />
        </>)}
    </section>
  );
}
