/**
 * Time left as "2h 15m" from an hour up, "4m 05s" under it and "42s" under a minute
 * (DESIGN.md, Decision card). Whole seconds are rounded up, so it reads "0s" only at the
 * moment the time is gone.
 */
export function formatTimeLeft(ms: number): string {
  const seconds = Math.max(0, Math.ceil(ms / 1000));
  const pad = (value: number) => String(value).padStart(2, "0");
  if (seconds < 60) return `${String(seconds)}s`;
  if (seconds < 3600) {
    return `${String(Math.floor(seconds / 60))}m ${pad(seconds % 60)}s`;
  }
  return `${String(Math.floor(seconds / 3600))}h ${pad(Math.floor((seconds % 3600) / 60))}m`;
}

/** A moment as an ISO string, shown in the browser's own time zone and language. */
export function formatWhen(iso: string): string {
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(iso));
}
