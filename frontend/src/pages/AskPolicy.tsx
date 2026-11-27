import { useEffect, useRef, useState } from "react";
import type { QAAnswer } from "@/api/client";
import { useAsk, useEscalate } from "@/api/hooks";
import { Avatar, Citation, Icon, PageHead, Pill } from "@/components/ui";
import { useSession } from "@/context/session";
import { useToast } from "@/context/toast";
import { pct } from "@/lib/format";

type Msg = { id: number; q: string; a?: QAAnswer; error?: string; helpful?: "yes" | "no"; escalated?: boolean };

const SUGGESTIONS = [
  "Can we store customer data in Google Sheets?",
  "How fast must we report a data breach?",
  "Can I share customer data with a new vendor?",
  "How long do we keep customer records?",
];
const VERDICT: Record<QAAnswer["answer_type"], { label: string; tone: string }> = {
  yes: { label: "Yes", tone: "success" }, no: { label: "No", tone: "critical" }, depends: { label: "It depends", tone: "warning" },
  info: { label: "Policy guidance", tone: "reg" }, not_covered: { label: "Not covered", tone: "pending" },
};

export default function AskPolicy() {
  const { user } = useSession();
  const notify = useToast();
  const ask = useAsk();
  const escalate = useEscalate();
  const [messages, setMessages] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [hint, setHint] = useState<string | null>(null);
  const end = useRef<HTMLDivElement>(null);
  // block body: scrollIntoView returns a Promise in recent Chromium, which must not be returned to React
  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [messages]);

  const patch = (id: number, p: Partial<Msg>) => setMessages((v) => v.map((m) => (m.id === id ? { ...m, ...p } : m)));

  const send = (text: string) => {
    const q = text.trim();
    if (ask.isPending) return;
    if (q.length < 5) { setHint("Type a question of at least 5 characters, e.g. “Can I work from home?”"); return; }
    setHint(null);
    const id = Date.now();
    setMessages((v) => [...v, { id, q }]);
    setInput("");
    ask.mutate({ question: q }, {
      onSuccess: (a) => patch(id, { a }),
      onError: (e) => patch(id, { error: e.message }),
    });
  };

  const raise = (m: Msg) => escalate.mutate({ question: m.q }, {
    onSuccess: (r) => { patch(m.id, { escalated: true }); notify((r as { message?: string }).message ?? "Sent to Compliance."); },
    onError: (e) => notify(e.message, "error"),
  });

  return (
    <>
      <PageHead eyebrow="EMPLOYEE ASSISTANT" title="Ask Policy" description="Get grounded answers from Acme FinServ’s approved policy handbook." />
      <div className="chat-layout">
        <section className="chat card">
          <div className="chat-note"><Icon name="shield" /><span><b>Approved sources only</b>
            Answers come only from approved internal policies, with citations. Always confirm with Compliance for edge cases.</span></div>
          <div className="messages" aria-live="polite">
            {messages.length === 0 && <p className="muted" style={{ textAlign: "center", marginTop: 40 }}>Ask a question about company policy, or pick a suggestion.</p>}
            {messages.map((m) => (
              <div key={m.id}>
                <div className="message user-msg"><p>{m.q}</p><Avatar name={user?.name} small /></div>
                <div className="message ai-msg">
                  <span className="bot"><Icon name="spark" /></span>
                  <div>
                    <small>COMPLYX POLICY ASSISTANT</small>
                    {!m.a && !m.error && <p><span className="typing"><i /><i /><i /></span></p>}
                    {m.error && <p className="danger-text">{m.error}</p>}
                    {m.a && (
                      <>
                        <p><Pill tone={VERDICT[m.a.answer_type].tone}>{VERDICT[m.a.answer_type].label}</Pill> {m.a.answer}</p>
                        {m.a.grounded ? (
                          <>
                            <div className="ai-meta">
                              {m.a.citations.map((c) => <Citation key={c.ref} quote={`${c.title} — ${c.section_title}: ${c.text}`}>{c.ref}</Citation>)}
                              <Pill>{pct(m.a.confidence)} confidence</Pill>
                            </div>
                            <div className="helpful">Was this helpful?
                              <button className={m.helpful === "yes" ? "chosen" : ""} onClick={() => patch(m.id, { helpful: "yes" })}>Yes</button>
                              <button className={m.helpful === "no" ? "chosen" : ""} onClick={() => patch(m.id, { helpful: "no" })}>No</button>
                              {m.helpful === "no" && !m.escalated && <button onClick={() => raise(m)}>Ask Compliance</button>}
                            </div>
                          </>
                        ) : m.escalated
                          ? <Pill tone="success">✓ Sent to the Compliance team</Pill>
                          : <button className="secondary" onClick={() => raise(m)} disabled={escalate.isPending}>Raise to Compliance</button>}
                      </>
                    )}
                  </div>
                </div>
              </div>
            ))}
            <div ref={end} />
          </div>
          <form className="chat-input" onSubmit={(e) => { e.preventDefault(); send(input); }}>
            <input value={input} onChange={(e) => { setInput(e.target.value); setHint(null); }} placeholder="Ask about an approved policy…"
                   aria-label="Your question" maxLength={1000} aria-describedby="ask-hint" />
            <button className="primary" type="submit" disabled={ask.isPending} aria-label="Send" title={ask.isPending ? "Waiting for the answer…" : "Send"}>
              {ask.isPending ? <span className="spinner small" /> : <Icon name="arrow" />}</button>
          </form>
          <p id="ask-hint" className={`ask-hint ${hint ? "show" : ""}`} role="status">{hint ?? ""}</p>
        </section>
        <aside className="suggestions card">
          <span>TRY ASKING</span>
          {SUGGESTIONS.map((q) => <button key={q} onClick={() => send(q)} disabled={ask.isPending}>{q}<Icon name="arrow" /></button>)}
          <div><Icon name="shield" /><b>Policy boundary</b><p>This assistant cannot interpret law or give legal advice. Draft policies are never used. Unanswered questions can be routed to Compliance.</p></div>
        </aside>
      </div>
    </>
  );
}
