import { useNavigate } from "react-router-dom";
import { useDashboard, usePolicies, useSeed } from "@/api/hooks";
import { Avatar, Empty, ErrorBox, Icon, Loading, PageHead, Pill, SeverityPill } from "@/components/ui";
import { useSession } from "@/context/session";
import { useToast } from "@/context/toast";
import { daysLabel, fmtDate, fmtLongDate, regulatorTone, SEVERITIES, severityLabel } from "@/lib/format";

export default function Dashboard() {
  const navigate = useNavigate();
  const { isOfficer } = useSession();
  const notify = useToast();
  const dash = useDashboard();
  const policies = usePolicies();
  const seed = useSeed();

  if (dash.isPending) return <Loading label="Loading compliance overview…" />;
  if (dash.isError) return <ErrorBox error={dash.error} onRetry={() => dash.refetch()} />;
  const d = dash.data;

  const needsSetup = policies.data && policies.data.length === 0;
  const runSeed = () => seed.mutate(undefined, {
    onSuccess: (r) => notify(`Loaded ${r.policies} policies (${r.policy_sections} sections), ${r.controls} controls and ${r.users} users.`),
    onError: (e) => notify(e.message, "error"),
  });

  const kpis = [
    { label: "Open obligations", value: d.open_obligations, note: `Across ${Object.keys(d.by_regulator).length} regulators`, to: "/review?status=all", icon: "review" },
    { label: "Pending review", value: d.pending_review, note: "Requires officer decision", to: "/review", icon: "review" },
    { label: "Critical gaps", value: d.critical_gaps, note: "Immediate attention", to: "/review?status=all&severity=critical", icon: "review" },
    { label: "Overdue actions", value: d.overdue_actions, note: "Past due date", to: "/actions", icon: "history" },
    { label: "Due in next 30 days", value: d.due_next_30_days, note: "Upcoming deadlines", to: "/actions", icon: "check" },
  ];

  const openTotal = SEVERITIES.reduce((n, s) => n + (d.by_severity[s] ?? 0), 0);
  const maxSev = Math.max(1, ...SEVERITIES.map((s) => d.by_severity[s] ?? 0));
  const gap = d.by_coverage.gap ?? 0, partial = d.by_coverage.partial ?? 0, covered = d.by_coverage.covered ?? 0;
  const mappedTotal = gap + partial + covered;
  const g = mappedTotal ? (gap / mappedTotal) * 100 : 0;
  const p = mappedTotal ? ((gap + partial) / mappedTotal) * 100 : 0;
  const donut = mappedTotal
    ? `conic-gradient(#e05257 0 ${g}%, #e5b53b ${g}% ${p}%, #30a777 ${p}%)`
    : "conic-gradient(#e4e8ef 0 100%)";

  return (
    <>
      <PageHead eyebrow={fmtLongDate(d.today)} title="Compliance overview"
                description="Here’s what needs attention across Acme FinServ Ltd.">
        {isOfficer && <button className="primary" onClick={() => navigate("/ingest")}><Icon name="upload" /> Ingest circular</button>}
      </PageHead>

      {needsSetup && (
        <section className="card setup-card">
          <span className="kpi-icon"><Icon name="shield" /></span>
          <div><h2>Load the policy handbook and control register</h2>
            <p>ComplyX maps every regulatory obligation to your approved policies and controls. Load them before analysing circulars.</p></div>
          {isOfficer
            ? <button className="primary" onClick={runSeed} disabled={seed.isPending}>{seed.isPending ? "Loading…" : "Load reference data"}</button>
            : <span className="muted small-text">Ask a compliance officer to load them.</span>}
        </section>
      )}

      <div className="kpi-grid">
        {kpis.map((k, i) => (
          <button className="kpi" key={k.label} onClick={() => navigate(k.to)}>
            <span className={`kpi-icon k${i}`}><Icon name={k.icon} /></span>
            <div><small>{k.label}</small><strong>{k.value}</strong><em>{k.note}</em></div>
            <Icon name="chevron" />
          </button>
        ))}
      </div>

      <div className="dashboard-grid">
        <section className="card">
          <div className="card-head"><div><h2>Open findings by severity</h2><p>Current exposure across active circulars</p></div><Pill>{openTotal} total</Pill></div>
          <div className="bar-chart">
            {SEVERITIES.map((s) => {
              const n = d.by_severity[s] ?? 0;
              return (
                <button key={s} className="bar-row" style={{ border: 0, background: "none", width: "100%", padding: 0 }}
                        onClick={() => navigate(`/review?status=all&severity=${s}`)}>
                  <span style={{ textAlign: "left" }}>{severityLabel(s)}</span>
                  <div><i className={`sev-bg ${s}`} style={{ width: `${(n / maxSev) * 100}%` }} /></div>
                  <b>{n}</b>
                </button>
              );
            })}
          </div>
        </section>
        <section className="card">
          <div className="card-head"><div><h2>Control coverage</h2><p>Mapping across {mappedTotal} obligations</p></div></div>
          <div className="donut-wrap">
            <div className="donut" style={{ background: donut }} role="img"
                 aria-label={`${covered} covered, ${partial} partial, ${gap} gaps`}>
              <b>{mappedTotal ? Math.round((covered / mappedTotal) * 100) : 0}%</b><span>covered</span>
            </div>
            <div className="legend">
              <p><i className="dot red" />Gap <b>{gap}</b></p>
              <p><i className="dot amber" />Partial <b>{partial}</b></p>
              <p><i className="dot green" />Covered <b>{covered}</b></p>
            </div>
          </div>
        </section>
      </div>

      <div className="dashboard-grid lower">
        <section className="card span2">
          <div className="card-head"><div><h2>Upcoming deadlines</h2><p>Open obligations, earliest first</p></div>
            <button className="text-btn" onClick={() => navigate("/actions")}>View actions <Icon name="arrow" /></button></div>
          {d.upcoming_deadlines.length === 0
            ? <p className="muted" style={{ padding: 18 }}>No open deadlines.</p>
            : <div className="table-wrap"><table>
                <thead><tr><th>Obligation</th><th>Regulator</th><th>Severity</th><th>Owner</th><th>Due date</th><th>Days left</th><th>Status</th></tr></thead>
                <tbody>{d.upcoming_deadlines.map((r) => (
                  <tr key={r.finding_id} onClick={() => navigate(`/review/${r.finding_id}`)}>
                    <td><b>{r.requirement.length > 70 ? r.requirement.slice(0, 70) + "…" : r.requirement}</b><br /><small className="muted">{r.finding_code} · {r.document_code}</small></td>
                    <td><Pill tone={regulatorTone(r.regulator)}>{r.regulator}</Pill></td>
                    <td><SeverityPill severity={r.severity} /></td>
                    <td>{r.owner ? <span className="owner"><Avatar name={r.owner} small />{r.owner}</span> : "—"}</td>
                    <td className="nowrap">{fmtDate(r.due_date)}</td>
                    <td className={`nowrap ${r.days_left < 7 ? "danger-text" : ""}`}><b>{daysLabel(r.days_left)}</b></td>
                    <td><Pill tone={r.status === "pending_review" ? "pending" : r.status === "in_progress" ? "blue" : "neutral"}>
                      {r.status === "pending_review" ? "Pending review" : r.status === "in_progress" ? "In Progress" : r.status === "open" ? "Open" : r.status}</Pill></td>
                  </tr>))}
                </tbody></table></div>}
        </section>
        <section className="card recent">
          <div className="card-head"><div><h2>Recently ingested</h2><p>Latest regulatory circulars</p></div></div>
          {d.recent_documents.length === 0
            ? <Empty icon="↑" title="No circulars yet" text="Ingest a circular to start."/>
            : d.recent_documents.map((c) => (
              <button key={c.id} onClick={() => navigate(`/circulars/${c.id}`)}>
                <Pill tone={regulatorTone(c.regulator)}>{c.regulator}</Pill>
                <span><b>{c.title}</b><small>{fmtDate(c.issue_date)} · {c.obligation_count} obligations</small></span>
                <Pill tone={c.status === "analysed" ? (c.pending_review_count ? "warning" : "success") : c.status === "error" ? "critical" : "pending"}>
                  {c.status === "analysed" ? (c.pending_review_count ? `${c.pending_review_count} to review` : "Reviewed") :
                    c.status === "analysing" ? "Analysing…" : c.status === "error" ? "Error" : "Not analysed"}</Pill>
              </button>))}
        </section>
      </div>
    </>
  );
}
