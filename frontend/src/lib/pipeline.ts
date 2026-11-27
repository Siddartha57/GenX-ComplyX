import type { PipelineStep } from "@/api/client";

/** Summarise the 5 agent steps: finished, failed (which step), or still in progress. */
export function pipelineState(steps: PipelineStep[] | undefined) {
  const s = steps ?? [];
  const failed = s.find((x) => x.status === "error");
  const done = s.length > 0 && s.every((x) => x.status === "done");
  return { failed, done, inProgress: s.length > 0 && !done && !failed };
}
