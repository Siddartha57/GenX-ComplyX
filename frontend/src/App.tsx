/**
 * Phase 7 placeholder: proves the frontend is wired to the frozen API with full typing.
 * Phase 8 replaces this with the real screens (from the Figma Make design).
 */
import { useQuery } from "@tanstack/react-query";
import { api, API_BASE_URL, unwrap, type Dashboard } from "@/api/client";

export default function App() {
  const health = useQuery({ queryKey: ["health"], queryFn: () => unwrap(api.GET("/health")) });
  const dashboard = useQuery<Dashboard>({ queryKey: ["dashboard"], queryFn: () => unwrap(api.GET("/dashboard")) });

  return (
    <main className="mx-auto max-w-3xl p-8 font-sans">
      <h1 className="text-2xl font-semibold text-navy">ComplyX</h1>
      <p className="mb-6 text-slate-500">API connection check: the real UI arrives in Phase 8.</p>

      <section className="rounded-lg border bg-white p-4 shadow-sm">
        <h2 className="mb-2 font-medium">Backend ({API_BASE_URL})</h2>
        {health.isPending && <p>Connecting…</p>}
        {health.isError && <p className="text-sev-critical">✗ {health.error.message}</p>}
        {health.data && (
          <p className="text-teal">
            ✓ Connected: LLM mode <b>{String(health.data.llm_mode)}</b>, model {String(health.data.model)}
          </p>
        )}
      </section>

      {dashboard.data && (
        <section className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-5">
          {(
            [
              ["Open obligations", dashboard.data.open_obligations],
              ["Pending review", dashboard.data.pending_review],
              ["Critical gaps", dashboard.data.critical_gaps],
              ["Overdue actions", dashboard.data.overdue_actions],
              ["Due ≤ 30 days", dashboard.data.due_next_30_days],
            ] as const
          ).map(([label, value]) => (
            <div key={label} className="rounded-lg border bg-white p-3 shadow-sm">
              <div className="text-2xl font-semibold">{value}</div>
              <div className="text-xs text-slate-500">{label}</div>
            </div>
          ))}
        </section>
      )}
    </main>
  );
}
