import type { ActionStatus, Coverage, ReviewStatus, Severity } from "@/api/client";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "2026-12-20" -> "20-Dec-2026" (Indian regulatory convention used across the UI). */
export function fmtDate(iso?: string | null): string {
  if (!iso) return "—";
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  if (!y || !m || !d) return iso;
  return `${String(d).padStart(2, "0")}-${MONTHS[m - 1]}-${y}`;
}

/** ISO timestamp -> "28-Nov-2026 17:25" in the viewer's local time. */
export function fmtDateTime(iso?: string | null): string {
  if (!iso) return "—";
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return iso;
  const p = (n: number) => String(n).padStart(2, "0");
  return `${p(dt.getDate())}-${MONTHS[dt.getMonth()]}-${dt.getFullYear()} ${p(dt.getHours())}:${p(dt.getMinutes())}`;
}

export function fmtLongDate(iso: string): string {
  const dt = new Date(`${iso}T00:00:00`);
  return dt.toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long", year: "numeric" }).toUpperCase();
}

export const pct = (x: number) => `${Math.round(x * 100)}%`;

export const SEVERITIES: Severity[] = ["critical", "high", "medium", "low"];
export const COVERAGES: Coverage[] = ["gap", "partial", "covered"];

export const severityLabel = (s: Severity) => s.charAt(0).toUpperCase() + s.slice(1);
export const coverageLabel = (c: Coverage) => ({ gap: "Gap", partial: "Partial", covered: "Covered" })[c];

export const reviewLabel: Record<ReviewStatus, string> = {
  pending_review: "Pending officer review",
  approved: "Approved",
  edited: "Edited & approved",
  rejected: "Rejected",
};
export const reviewTone: Record<ReviewStatus, string> = {
  pending_review: "pending", approved: "success", edited: "success", rejected: "critical",
};

export const actionLabel: Record<ActionStatus, string> = {
  draft: "Draft", open: "Open", in_progress: "In Progress", done: "Done", cancelled: "Cancelled",
};

export const regulatorTone = (r: string) => (r === "MeitY" ? "purple" : "reg");

export function daysLabel(days: number): string {
  if (days < 0) return `${-days} day${days === -1 ? "" : "s"} overdue`;
  if (days === 0) return "Due today";
  return `${days} day${days === 1 ? "" : "s"}`;
}

/** Download rows as a CSV file (client-side export of what is on screen). */
export function downloadCsv(filename: string, header: string[], rows: (string | number | null | undefined)[][]) {
  const esc = (v: string | number | null | undefined) => {
    const s = v == null ? "" : String(v);
    return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  const csv = "﻿" + [header, ...rows].map((r) => r.map(esc).join(",")).join("\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
