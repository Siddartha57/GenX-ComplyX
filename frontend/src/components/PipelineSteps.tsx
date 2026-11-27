import type { PipelineStep } from "@/api/client";

const AGENT: Record<PipelineStep["step"], string> = {
  ingestion: "Ingestion Agent",
  extraction: "Obligation Extraction Agent",
  citation_check: "Citation Verifier",
  mapping: "Mapping & Gap Agent",
  drafting: "Drafting Agent",
};

/** The 5-step agent progress strip, driven by GET /documents/{id}/pipeline. */
export default function PipelineSteps({ steps }: { steps: PipelineStep[] }) {
  return (
    <div className="pipeline-steps">
      {steps.map((s, i) => {
        const cls = s.status === "done" ? "done" : s.status === "running" ? "running" : s.status === "error" ? "error" : "";
        return (
          <div className={`pipeline-step ${cls}`} key={s.step}>
            <span style={s.status === "error" ? { background: "#fff0f0", color: "#c33d45" } : undefined}>
              {s.status === "done" ? "✓" : s.status === "error" ? "!" : i + 1}
            </span>
            <div>
              <b>{AGENT[s.step]}</b>
              {s.status === "done" && <p>{s.message}</p>}
              {s.status === "running" && <div className="skeleton"><i /><i /></div>}
              {s.status === "pending" && <p>Waiting…</p>}
              {s.status === "error" && <p className="danger-text">{s.message}</p>}
            </div>
          </div>
        );
      })}
    </div>
  );
}
