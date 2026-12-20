import type { Run } from "@/api/runs";

/** How long a Run took, as "42s", "3m 05s" or "1h 02m". `null` while it is still going. */
export function runDuration(
  run: Pick<Run, "started_at" | "ended_at">,
): string | null {
  if (run.ended_at === null) return null;
  const seconds = Math.max(
    0,
    Math.round(
      (new Date(run.ended_at).getTime() - new Date(run.started_at).getTime()) /
        1000,
    ),
  );
  const pad = (value: number) => String(value).padStart(2, "0");
  if (seconds < 60) return `${String(seconds)}s`;
  if (seconds < 3600) {
    return `${String(Math.floor(seconds / 60))}m ${pad(seconds % 60)}s`;
  }
  return `${String(Math.floor(seconds / 3600))}h ${pad(Math.floor((seconds % 3600) / 60))}m`;
}

/**
 * What a Run cost, as the vendor reported it and the core stored it: shown, never
 * worked out here. Under a cent it keeps four places, so a cheap Run isn't "$0.00".
 */
export function runCost(run: Pick<Run, "cost_usd">): string {
  const places = run.cost_usd > 0 && run.cost_usd < 0.01 ? 4 : 2;
  return `$${run.cost_usd.toFixed(places)}`;
}

/** When a Run started, in the browser's own time zone and language. */
export function runStarted(run: Pick<Run, "started_at">): string {
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(run.started_at));
}
