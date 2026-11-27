import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useDocuments } from "@/api/hooks";
import { Empty, ErrorBox, Icon, Loading, PageHead, Pagination, Pill } from "@/components/ui";
import { useSession } from "@/context/session";
import { fmtDate, regulatorTone } from "@/lib/format";
import { useDebounced } from "@/lib/hooks";

const PAGE = 10;

export function statusPill(d: { status: string; pending_review_count: number }) {
  if (d.status === "analysed")
    return d.pending_review_count
      ? <Pill tone="warning">{d.pending_review_count} pending review</Pill>
      : <Pill tone="success">Analysed</Pill>;
  if (d.status === "analysing") return <Pill tone="blue"><span className="spinner small" /> Analysing…</Pill>;
  if (d.status === "error") return <Pill tone="critical">Analysis error</Pill>;
  return <Pill tone="pending">Not analysed</Pill>;
}

export default function Circulars() {
  const navigate = useNavigate();
  const { isOfficer } = useSession();
  const [search, setSearch] = useState("");
  const [regulator, setRegulator] = useState("");
  const [page, setPage] = useState(1);
  const q = useDebounced(search);
  useEffect(() => { setPage(1); }, [q, regulator]);

  const docs = useDocuments({ q: q || undefined, regulator: regulator || undefined, limit: PAGE, offset: (page - 1) * PAGE });

  return (
    <>
      <PageHead eyebrow="REGULATORY LIBRARY" title="Circulars" description="Source documents and AI-extracted obligations.">
        {isOfficer && <button className="primary" onClick={() => navigate("/ingest")}><Icon name="upload" /> Ingest circular</button>}
      </PageHead>
      <section className="card">
        <div className="table-tools">
          <div className="search small"><Icon name="search" />
            <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search title, reference…" aria-label="Search circulars" /></div>
          <select value={regulator} onChange={(e) => setRegulator(e.target.value)} aria-label="Regulator">
            <option value="">All regulators</option>{["RBI", "SEBI", "IRDAI", "MeitY"].map((r) => <option key={r}>{r}</option>)}
          </select>
        </div>
        {docs.isPending ? <Loading /> : docs.isError ? <div style={{ padding: 14 }}><ErrorBox error={docs.error} onRetry={() => docs.refetch()} /></div> :
          docs.data.total === 0 ? (
            <Empty icon="↑" title={q || regulator ? "No circulars match" : "No circulars yet"}
                   text={q || regulator ? "Try a different search or filter." : "Ingest a circular PDF or regulator URL to get started."}>
              {isOfficer && !q && !regulator && <button className="primary" onClick={() => navigate("/ingest")}>Ingest circular</button>}
            </Empty>
          ) : (
            <>
              <div className="table-wrap"><table>
                <thead><tr><th>Regulator</th><th>Circular</th><th>Issued</th><th>Obligations</th><th>Status</th><th /></tr></thead>
                <tbody>{docs.data.items.map((c) => (
                  <tr key={c.id} onClick={() => navigate(`/circulars/${c.id}`)} tabIndex={0}
                      onKeyDown={(e) => e.key === "Enter" && navigate(`/circulars/${c.id}`)}>
                    <td><Pill tone={regulatorTone(c.regulator)}>{c.regulator}</Pill></td>
                    <td><b>{c.title}</b><br /><small className="muted">{c.code}{c.ref_no ? ` · ${c.ref_no}` : ""}</small>
                      {c.is_sample && <><br /><Pill tone="sample">SAMPLE — FOR DEMO ONLY</Pill></>}</td>
                    <td className="nowrap">{fmtDate(c.issue_date)}</td>
                    <td>{c.status === "analysed" ? `${c.obligation_count} obligations` : `${c.clause_count} clauses`}</td>
                    <td>{statusPill(c)}</td>
                    <td><Icon name="chevron" /></td>
                  </tr>))}
                </tbody></table></div>
              <Pagination page={page} pageSize={PAGE} total={docs.data.total} onChange={setPage} />
            </>
          )}
      </section>
    </>
  );
}
