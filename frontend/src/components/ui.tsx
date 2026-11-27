/** Shared UI building blocks. Visual components are taken from the Figma Make prototype. */
import { useEffect, useState, type ReactNode } from "react";
import { downloadFile, type ReviewStatus } from "@/api/client";
import { useToast } from "@/context/toast";
import { wordDiff } from "@/lib/diff";
import { pct, reviewLabel, reviewTone } from "@/lib/format";

const ICONS: Record<string, ReactNode> = {
  grid: <><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></>,
  menu: <path d="M4 6h16M4 12h16M4 18h16"/>,
  upload: <><path d="M12 16V4m0 0L7 9m5-5 5 5"/><path d="M4 15v5h16v-5"/></>,
  file: <><path d="M6 2h8l5 5v15H6z"/><path d="M14 2v6h5M9 13h6M9 17h6"/></>,
  review: <><path d="M9 11l2 2 4-5"/><rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 3V1m8 2V1"/></>,
  check: <><circle cx="12" cy="12" r="9"/><path d="M8 12l3 3 5-6"/></>,
  shield: <><path d="M12 2l8 4v6c0 5-3.5 8-8 10-4.5-2-8-5-8-10V6z"/><path d="M9 12l2 2 4-5"/></>,
  history: <><path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5m4-2v6l4 2"/></>,
  chat: <><path d="M4 4h16v13H8l-4 4z"/><path d="M8 9h8M8 13h5"/></>,
  search: <><circle cx="10.5" cy="10.5" r="6.5"/><path d="M16 16l5 5"/></>,
  bell: <><path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9"/><path d="M10 21h4"/></>,
  arrow: <path d="M5 12h14m-5-5 5 5-5 5"/>,
  chevron: <path d="M9 18l6-6-6-6"/>,
  close: <path d="M6 6l12 12M18 6L6 18"/>,
  spark: <path d="M12 2l1.5 5.5L19 9l-5.5 1.5L12 16l-1.5-5.5L5 9l5.5-1.5z"/>,
  download: <><path d="M12 3v12m0 0 5-5m-5 5-5-5"/><path d="M4 19h16"/></>,
  link: <><path d="M10 13a5 5 0 0 0 7.5.5l2-2a5 5 0 0 0-7-7l-1 1"/><path d="M14 11a5 5 0 0 0-7.5-.5l-2 2a5 5 0 0 0 7 7l1-1"/></>,
  more: <><circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/></>,
  refresh: <><path d="M20 11a8 8 0 1 0-2.3 5.7"/><path d="M20 4v7h-7"/></>,
  users: <><circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/><path d="M16 4.5a3.5 3.5 0 0 1 0 7M18 14.5a6.5 6.5 0 0 1 3.5 5.5"/></>,
  logout: <><path d="M15 4h4a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1h-4"/><path d="M10 16l-4-4 4-4M6 12h10"/></>,
  plus: <path d="M12 5v14M5 12h14"/>,
};

export function Icon({ name, size = 18 }: { name: keyof typeof ICONS | string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
         strokeLinecap="round" strokeLinejoin="round" aria-hidden>{ICONS[name]}</svg>
  );
}

export function Pill({ children, tone = "neutral", title }: { children: ReactNode; tone?: string; title?: string }) {
  return <span className={`pill ${tone}`} title={title}>{children}</span>;
}

/** Clause citation chip; hovering shows the exact quoted text. */
export function Citation({ children, quote }: { children: ReactNode; quote?: string }) {
  return <span className="citation" data-tip={quote || undefined} tabIndex={quote ? 0 : undefined}>{children}</span>;
}

export function AiMeta({ confidence, clause, verified = true, quote, status }: {
  confidence: number; clause: string; verified?: boolean; quote?: string; status?: ReviewStatus;
}) {
  return (
    <div className="ai-meta">
      <Pill tone="ai"><Icon name="spark" size={12} /> AI</Pill>
      <Pill title="AI confidence (capped at 50% when the citation is unverified)">{pct(confidence)} confidence</Pill>
      <Citation quote={quote}>§ {clause}</Citation>
      <Pill tone={verified ? "success" : "warning"}>
        {verified ? "✓ Citation verified" : "⚠ Citation unverified — confidence capped"}
      </Pill>
      {status && <Pill tone={reviewTone[status]}>{reviewLabel[status]}</Pill>}
    </div>
  );
}

export function Avatar({ name, small = false }: { name?: string | null; small?: boolean }) {
  const initials = (name ?? "?").split(" ").map((x) => x[0]).join("").slice(0, 2);
  return <span className={`avatar ${small ? "small" : ""}`} title={name ?? undefined}>{initials}</span>;
}

export function PageHead({ eyebrow, title, description, children }: {
  eyebrow: string; title: string; description?: ReactNode; children?: ReactNode;
}) {
  return (
    <div className="page-head">
      <div><small>{eyebrow}</small><h1>{title}</h1>{description && <p>{description}</p>}</div>
      {children && <div className="head-actions">{children}</div>}
    </div>
  );
}

export function ReviewSection({ n, title, children }: { n: string; title: string; children: ReactNode }) {
  return (
    <section className="review-section">
      <div className="section-title"><span>{n}</span><h3>{title}</h3></div>
      <div className="section-body">{children}</div>
    </section>
  );
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return <div className="loading"><span className="spinner" />{label}</div>;
}

export function ErrorBox({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const msg = error instanceof Error ? error.message : String(error);
  return (
    <div className="error-box" role="alert">
      <span><b>Something went wrong</b>{msg}</span>
      {onRetry && <button className="secondary" onClick={onRetry}><Icon name="refresh" size={14} /> Retry</button>}
    </div>
  );
}

export function Empty({ title, text, children, icon = "✓" }: { title: string; text?: string; children?: ReactNode; icon?: string }) {
  return <div className="empty"><span>{icon}</span><h2>{title}</h2>{text && <p>{text}</p>}{children}</div>;
}

/** Page numbers with ellipsis: 1 … 4 5 [6] 7 8 … 20 */
function pageList(current: number, last: number): (number | "…")[] {
  const out: (number | "…")[] = [];
  for (let p = 1; p <= last; p++) {
    if (p === 1 || p === last || Math.abs(p - current) <= 1) out.push(p);
    else if (out[out.length - 1] !== "…") out.push("…");
  }
  return out;
}

export function Pagination({ page, pageSize, total, onChange, compact = false }: {
  page: number; pageSize: number; total: number; onChange: (p: number) => void; compact?: boolean;
}) {
  const last = Math.max(1, Math.ceil(total / pageSize));
  if (total <= pageSize && page === 1) return null;
  const from = total === 0 ? 0 : (page - 1) * pageSize + 1;
  const to = Math.min(total, page * pageSize);
  return (
    <nav className="pagination" aria-label="Pagination">
      <span>Showing {from}–{to} of {total}</span>
      <div className="pages">
        <button onClick={() => onChange(page - 1)} disabled={page <= 1} aria-label="Previous page">‹</button>
        {!compact && pageList(page, last).map((p, i) =>
          p === "…" ? <span key={`g${i}`} className="gap">…</span> :
            <button key={p} className={p === page ? "active" : ""} onClick={() => onChange(p)}
                    aria-current={p === page ? "page" : undefined}>{p}</button>)}
        {compact && <span className="gap">{page} / {last}</span>}
        <button onClick={() => onChange(page + 1)} disabled={page >= last} aria-label="Next page">›</button>
      </div>
    </nav>
  );
}

/** Download a file from the API with the login token (a plain link can't send it). */
export function DownloadButton({ path, filename, children }: { path: string; filename: string; children: ReactNode }) {
  const notify = useToast();
  const [busy, setBusy] = useState(false);
  const run = () => {
    setBusy(true);
    downloadFile(path, filename)
      .catch((e: Error) => notify(e.message, "error"))
      .finally(() => setBusy(false));
  };
  return (
    <button type="button" className="secondary" onClick={run} disabled={busy}>
      {busy ? <span className="spinner small" /> : <Icon name="download" />} {children}
    </button>
  );
}

export function Drawer({ onClose, children }: { onClose: () => void; children: ReactNode }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <>
      <div className="drawer-backdrop" onClick={onClose} />
      <aside className="drawer" role="dialog" aria-modal="true">
        <button className="drawer-close" onClick={onClose} aria-label="Close"><Icon name="close" /></button>
        {children}
      </aside>
    </>
  );
}

/** Redline: deletions struck in red, insertions in green. */
export function Redline({ before, after }: { before: string; after: string }) {
  return (
    <p className="pre-wrap">
      {wordDiff(before, after).map((p, i) =>
        p.type === "del" ? <del key={i}>{p.text}</del> : p.type === "ins" ? <ins key={i}>{p.text}</ins> : <span key={i}>{p.text}</span>)}
    </p>
  );
}

export function SeverityPill({ severity, upper = false }: { severity: string; upper?: boolean }) {
  const label = severity.charAt(0).toUpperCase() + severity.slice(1);
  return <Pill tone={severity}>{upper ? label.toUpperCase() : label}</Pill>;
}
