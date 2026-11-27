import { useEffect, useRef, useState, type DragEvent } from "react";
import { useNavigate } from "react-router-dom";
import { ApiError, type DocumentDetail } from "@/api/client";
import { useAnalyze, usePipeline, useUpload } from "@/api/hooks";
import PipelineSteps from "@/components/PipelineSteps";
import { pipelineState } from "@/lib/pipeline";
import { Icon, PageHead, Pill } from "@/components/ui";
import { useToast } from "@/context/toast";

const REGULATORS = ["RBI", "SEBI", "IRDAI", "MeitY"];

type Problem = { title: string; detail: string; existingId?: number };

function problemFrom(e: unknown): Problem {
  if (e instanceof ApiError) {
    if (e.status === 409) {
      const body = e.body as { document_id?: number } | undefined;
      return { title: "This circular was already ingested", detail: e.message, existingId: body?.document_id };
    }
    if (e.status === 422 && /scanned/i.test(e.message))
      return { title: "Could not parse PDF — scanned image detected", detail: "Run OCR on the document or upload a text-searchable PDF, then try again." };
    return { title: e.status === 422 ? "Could not read this circular" : "Upload failed", detail: e.message };
  }
  return { title: "Upload failed", detail: e instanceof Error ? e.message : String(e) };
}

export default function Ingest() {
  const navigate = useNavigate();
  const notify = useToast();
  const [file, setFile] = useState<File | null>(null);
  const [drag, setDrag] = useState(false);
  const [regulator, setRegulator] = useState("");
  const [title, setTitle] = useState("");
  const [doc, setDoc] = useState<DocumentDetail | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const input = useRef<HTMLInputElement>(null);

  const upload = useUpload();
  const analyze = useAnalyze();
  const pipeline = usePipeline(doc?.id ?? null);
  const state = pipelineState(pipeline.data);
  const busy = upload.isPending || analyze.isPending;

  useEffect(() => {
    if (doc && state.done) notify("Analysis complete — findings are ready for officer review.");
  }, [doc, state.done, notify]);

  const start = async (created: DocumentDetail) => {
    setDoc(created);
    try { await analyze.mutateAsync(created.id); }
    catch (e) { setProblem(problemFrom(e)); }
  };

  const submitFile = () => {
    if (!file) { input.current?.click(); return; }
    setProblem(null);
    upload.mutate({ file, regulator: regulator || undefined, title: title || undefined },
      { onSuccess: start, onError: (e) => setProblem(problemFrom(e)) });
  };

  const pick = (f: File | undefined) => {
    if (!f) return;
    if (!/\.pdf$/i.test(f.name) && f.type !== "application/pdf") { setProblem({ title: "PDF files only", detail: `“${f.name}” is not a PDF.` }); return; }
    if (f.size > 20 * 1024 * 1024) { setProblem({ title: "File too large", detail: "The maximum size is 20 MB." }); return; }
    setProblem(null); setFile(f);
  };
  const onDrop = (e: DragEvent) => { e.preventDefault(); setDrag(false); pick(e.dataTransfer.files[0]); };

  const reset = () => { setDoc(null); setFile(null); setProblem(null); setTitle(""); };

  return (
    <>
      <PageHead eyebrow="AI AGENT WORKFLOW" title="Ingest regulatory circular"
                description="Upload a circular and let ComplyX identify, map and draft — always subject to officer approval." />

      {!doc ? (
        <section className="card ingest-card">
          <div className="tabs"><span className="tab-title"><Icon name="upload" /> Upload PDF</span></div>
          <div className="form-area">
            <label>Regulator
              <select value={regulator} onChange={(e) => setRegulator(e.target.value)}>
                <option value="">Auto-detect</option>
                {REGULATORS.map((r) => <option key={r}>{r}</option>)}
              </select>
            </label>
            <label>Circular title
              <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Leave empty to detect from the document" maxLength={300} />
            </label>
            <>
                <input ref={input} className="file-input" type="file" accept="application/pdf,.pdf"
                       onChange={(e) => pick(e.target.files?.[0])} data-testid="file-input" />
                <button type="button" className={`dropzone ${drag ? "drag" : ""}`} onClick={() => input.current?.click()}
                        onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)} onDrop={onDrop}>
                  <span><Icon name="upload" size={28} /></span>
                  <b>Drop a circular PDF here, or click to browse</b>
                  <small>Text-searchable PDF up to 20 MB · try the samples in data/circulars/</small>
                  {file && <em className="picked">{file.name} · {(file.size / 1024).toFixed(0)} KB</em>}
                </button>
                <button className="primary wide" onClick={submitFile} disabled={busy}>
                  {busy ? <><span className="spinner small" /> Uploading…</> : file ? <>Upload &amp; analyse <Icon name="arrow" /></> : "Choose a PDF"}
                </button>
            </>
          </div>
        </section>
      ) : (
        <section className="card pipeline">
          <div className="pipeline-title">
            <span className="agent-orb"><Icon name="spark" /></span>
            <div>
              <small>COMPLYX AGENT PIPELINE · {doc.code}</small>
              <h2>{state.failed ? "Analysis stopped" : state.done ? "Analysis complete" : "Analysing circular…"}</h2>
              <p>{doc.title} {doc.is_sample && <Pill tone="sample">SAMPLE — for demo only</Pill>}</p>
            </div>
          </div>
          {pipeline.data ? <PipelineSteps steps={pipeline.data} /> : <div className="loading"><span className="spinner" />Starting…</div>}
          {(state.done || state.failed) && (
            <div className="pipeline-actions">
              <button className="secondary" onClick={reset}>Ingest another</button>
              <button className="secondary" onClick={() => navigate(`/circulars/${doc.id}`)}>Open circular</button>
              {state.done && <button className="primary" onClick={() => navigate(`/review?document=${doc.id}`)}>Go to Review Queue <Icon name="arrow" /></button>}
            </div>
          )}
        </section>
      )}

      {problem && (
        <div className="error-state" role="alert">
          <b>{problem.title}</b><span>{problem.detail}</span>
          {problem.existingId && <button onClick={() => navigate(`/circulars/${problem.existingId}`)}>Open existing circular</button>}
          <button onClick={() => { setProblem(null); if (doc && !state.done) reset(); }}>Dismiss</button>
        </div>
      )}
    </>
  );
}
