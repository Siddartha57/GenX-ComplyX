/**
 * Typed API client. All types come from `schema.d.ts`, which is GENERATED from the frozen
 * backend contract (`frontend/openapi.json`) — never edit it by hand. Regenerate with:
 *     python scripts/export_openapi.py   (repo root)
 *     npm run gen:api                    (frontend/)
 * If the backend contract changes, `npm run build` fails until the frontend is updated.
 */
import createClient from "openapi-fetch";
import type { components, paths } from "./schema";

export const API_BASE_URL: string = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

export const api = createClient<paths>({ baseUrl: API_BASE_URL });

// ---------------------------------------------------------------- domain types (aliases)
type S = components["schemas"];
export type User = S["UserOut"];
export type UserRole = User["role"];
export type Policy = S["PolicyOut"];
export type PolicySection = S["PolicySectionOut"];
export type Control = S["ControlOut"];
export type DocumentSummary = S["DocumentOut"];
export type DocumentDetail = S["DocumentDetail"];
export type Clause = S["ClauseOut"];
export type PipelineStep = S["PipelineStepOut"];
export type Obligation = S["ObligationOut"];
export type FindingListItem = S["FindingListItem"];
export type FindingDetail = S["FindingDetail"];
export type ReviewRequest = S["ReviewIn"];
export type FindingEdits = S["FindingEdits"];
export type ActionEdit = S["ActionEdit"];
export type ActionItem = S["ActionOut"];
export type ActionUpdate = S["ActionUpdateIn"];
export type Dashboard = S["DashboardOut"];
export type DeadlineItem = S["DeadlineItem"];
export type AuditEntry = S["AuditOut"];
export type Traceability = S["TraceabilityOut"];
export type QAAnswer = S["QAOut"];

export type Severity = FindingListItem["severity"];
export type Coverage = FindingListItem["coverage"];
export type ReviewStatus = FindingListItem["review_status"];
export type ActionStatus = ActionItem["status"];

// ---------------------------------------------------------------- errors
/** Error carrying the backend's human-readable `detail` message (e.g. "A comment is required..."). */
export class ApiError extends Error {
  constructor(public status: number, message: string, public body?: unknown) {
    super(message);
    this.name = "ApiError";
  }
}

function detailOf(body: unknown): string {
  if (body && typeof body === "object" && "detail" in body) {
    const d = (body as { detail: unknown }).detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d)) return d.map((e) => (e && typeof e === "object" && "msg" in e ? String(e.msg) : String(e))).join("; ");
  }
  return "Request failed";
}

/** Unwrap an openapi-fetch result: return data, or throw ApiError with the backend's message. */
export async function unwrap<T>(
  promise: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  let result;
  try {
    result = await promise;
  } catch {
    throw new ApiError(0, `Cannot reach the ComplyX API at ${API_BASE_URL} — is the backend running?`);
  }
  if (result.error !== undefined || !result.response.ok) {
    throw new ApiError(result.response.status, detailOf(result.error), result.error);
  }
  return result.data as T;
}

/** Multipart upload of a circular PDF (openapi-fetch needs FormData passed through as-is). */
export function uploadCircular(
  file: File,
  meta: { regulator?: string; title?: string; ref_no?: string; issue_date?: string } = {},
) {
  const form = new FormData();
  form.append("file", file);
  for (const [k, v] of Object.entries(meta)) if (v) form.append(k, v);
  // The generated type describes the multipart fields; the browser builds the actual body.
  type UploadBody = paths["/documents/upload"]["post"]["requestBody"]["content"]["multipart/form-data"];
  return unwrap(
    api.POST("/documents/upload", {
      body: form as unknown as UploadBody,
      bodySerializer: (b) => b as unknown as FormData,
    }),
  );
}

/** URL of a file download endpoint (for <a href>). */
export const downloadUrl = {
  auditCsv: (query = "") => `${API_BASE_URL}/audit/export.csv${query ? `?${query}` : ""}`,
  documentPdf: (docId: number) => `${API_BASE_URL}/documents/${docId}/file`,
};
