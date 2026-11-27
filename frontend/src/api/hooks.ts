/**
 * React Query hooks: one per endpoint. Every mutation invalidates all cached queries, so
 * counters (pending reviews, KPIs, kanban columns) stay consistent across screens.
 */
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  api,
  unwrap,
  uploadCircular,
  type ActionUpdate,
  type ReviewRequest,
} from "./client";
import { pipelineState } from "@/lib/pipeline";
import type { paths } from "./schema";

type Query<P extends keyof paths> = paths[P] extends { get: { parameters: { query?: infer Q } } } ? NonNullable<Q> : never;

export type Paged<T> = { items: T[]; total: number };

/** GET a paginated list: items + total from the X-Total-Count header. */
async function paged<T>(promise: Promise<{ data?: T[]; error?: unknown; response: Response }>): Promise<Paged<T>> {
  let res: Awaited<typeof promise> | undefined;
  const items = await unwrap(promise.then((r) => (res = r)));
  const total = Number(res?.response.headers.get("X-Total-Count") ?? items.length);
  return { items, total: Number.isFinite(total) ? total : items.length };
}

// ---------------------------------------------------------------- reference data
export const useHealth = () => useQuery({ queryKey: ["health"], queryFn: () => unwrap(api.GET("/health")), staleTime: 60_000 });
export const useUsers = () => useQuery({ queryKey: ["users"], queryFn: () => unwrap(api.GET("/users")), staleTime: 60_000 });
export const usePolicies = () => useQuery({ queryKey: ["policies"], queryFn: () => unwrap(api.GET("/policies")) });
export const useControls = () => useQuery({ queryKey: ["controls"], queryFn: () => unwrap(api.GET("/controls")) });
export const useTraceability = (code: string | null) =>
  useQuery({
    queryKey: ["traceability", code],
    enabled: !!code,
    queryFn: () => unwrap(api.GET("/policies/{code}/traceability", { params: { path: { code: code! } } })),
  });

// ---------------------------------------------------------------- dashboard
export const useDashboard = () =>
  useQuery({ queryKey: ["dashboard"], queryFn: () => unwrap(api.GET("/dashboard")), refetchInterval: 30_000 });

// ---------------------------------------------------------------- documents
export const useDocuments = (query: Query<"/documents">) =>
  useQuery({
    queryKey: ["documents", query],
    queryFn: () => paged(api.GET("/documents", { params: { query } })),
    placeholderData: keepPreviousData,
  });

/** Polls while the document is being analysed so the page updates live. */
export const useDocument = (id: number | null) =>
  useQuery({
    queryKey: ["document", id],
    enabled: id != null,
    queryFn: () => unwrap(api.GET("/documents/{doc_id}", { params: { path: { doc_id: id! } } })),
    refetchInterval: (q) => (q.state.data?.status === "analysing" ? 1200 : false),
  });

/** Live agent progress; polls until every step is done or one has failed. */
export const usePipeline = (id: number | null) =>
  useQuery({
    queryKey: ["pipeline", id],
    enabled: id != null,
    queryFn: () => unwrap(api.GET("/documents/{doc_id}/pipeline", { params: { path: { doc_id: id! } } })),
    refetchInterval: (q) => {
      const s = pipelineState(q.state.data);
      return s.done || s.failed ? false : 900;
    },
  });

// ---------------------------------------------------------------- findings
export const useFindings = (query: Query<"/findings">, enabled = true) =>
  useQuery({
    queryKey: ["findings", query],
    enabled,
    queryFn: () => paged(api.GET("/findings", { params: { query } })),
    placeholderData: keepPreviousData,
  });

export const useFinding = (id: number | null) =>
  useQuery({
    queryKey: ["finding", id],
    enabled: id != null,
    queryFn: () => unwrap(api.GET("/findings/{finding_id}", { params: { path: { finding_id: id! } } })),
  });

// ---------------------------------------------------------------- actions & audit
export const useActions = (query: Query<"/actions">, enabled = true) =>
  useQuery({
    queryKey: ["actions", query],
    enabled,
    queryFn: () => paged(api.GET("/actions", { params: { query } })),
    placeholderData: keepPreviousData,
  });

export const useAudit = (query: Query<"/audit">) =>
  useQuery({
    queryKey: ["audit", query],
    queryFn: () => paged(api.GET("/audit", { params: { query } })),
    placeholderData: keepPreviousData,
  });

// ---------------------------------------------------------------- mutations
function useInvalidatingMutation<V, R>(fn: (v: V) => Promise<R>) {
  const qc = useQueryClient();
  return useMutation({ mutationFn: fn, onSuccess: () => qc.invalidateQueries() });
}

export const useSeed = () => useInvalidatingMutation(() => unwrap(api.POST("/seed")));

export const useUpload = () =>
  useInvalidatingMutation((v: { file: File; regulator?: string; title?: string }) =>
    uploadCircular(v.file, { regulator: v.regulator, title: v.title }));

export const useFromUrl = () =>
  useInvalidatingMutation((v: { url: string; regulator?: string; title?: string }) =>
    unwrap(api.POST("/documents/from-url", {
      body: { url: v.url, regulator: v.regulator || null, title: v.title || null },
    })));

export const useAnalyze = () =>
  useInvalidatingMutation((docId: number) =>
    unwrap(api.POST("/documents/{doc_id}/analyze", { params: { path: { doc_id: docId } } })));

export const useReview = () =>
  useInvalidatingMutation((v: { id: number; body: ReviewRequest }) =>
    unwrap(api.POST("/findings/{finding_id}/review", { params: { path: { finding_id: v.id } }, body: v.body })));

export const useUpdateAction = () =>
  useInvalidatingMutation((v: { id: number; body: ActionUpdate }) =>
    unwrap(api.PATCH("/actions/{action_id}", { params: { path: { action_id: v.id } }, body: v.body })));

export const useAsk = () =>
  useMutation({
    mutationFn: (v: { question: string; user_id?: number }) => unwrap(api.POST("/qa", { body: v })),
  });

export const useEscalate = () =>
  useMutation({
    mutationFn: (v: { question: string; user_id?: number; note?: string }) =>
      unwrap(api.POST("/qa/escalate", { body: { note: "", ...v } })),
  });
