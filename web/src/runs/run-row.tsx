import {
  Ban,
  Check,
  Clock,
  Gauge,
  LoaderCircle,
  Pause,
  X,
  type LucideIcon,
} from "lucide-react";
import { Link } from "react-router";
import type { Outcome, Run } from "@/api/runs";
import { asTeamHue, TeamChip } from "@/components/team-chip";
import { teamPath } from "@/shell/TeamsNav";
import { runCost, runDuration, runStarted } from "./format";

/** Where a Run's transcript lives in the app, so a Run can be linked to directly. */
export function runPath(team: string, run: string): string {
  return `${teamPath(team)}/runs/${encodeURIComponent(run)}`;
}

interface OutcomeLook {
  label: string;
  icon: LucideIcon;
  /** The chip's colours, written out in full: Tailwind reads class names as written. */
  chip: string;
  /** What it means, for a Run that has no error line of its own (DESIGN.md, Run row). */
  means: string;
}

/** Every outcome a Run ends in, and a Run that has not ended (`running`). */
export const outcomeLooks: Record<Outcome | "running", OutcomeLook> = {
  succeeded: {
    label: "Succeeded",
    icon: Check,
    chip: "bg-success/10 text-success",
    means: "Finished",
  },
  failed: {
    label: "Failed",
    icon: X,
    chip: "bg-destructive/10 text-destructive",
    means: "Stopped on an error",
  },
  interrupted: {
    label: "Interrupted",
    icon: Pause,
    chip: "bg-muted text-foreground",
    means: "Stopped from outside before it finished",
  },
  "rate-limited": {
    label: "Rate-limited",
    icon: Clock,
    chip: "bg-warning/10 text-warning",
    means: "The model provider asked it to slow down",
  },
  capped: {
    label: "Capped",
    icon: Gauge,
    chip: "bg-warning/10 text-warning",
    means: "Reached a cap on turns, budget or time",
  },
  refused: {
    label: "Refused",
    icon: Ban,
    chip: "bg-destructive/10 text-destructive",
    means: "The model declined the work",
  },
  running: {
    label: "Running",
    icon: LoaderCircle,
    chip: "bg-muted text-foreground",
    means: "Still going",
  },
};

/** A Run's outcome as a chip: an icon and a word, never colour alone. */
export function OutcomeChip({ outcome }: { outcome: Outcome | null }) {
  const look = outcomeLooks[outcome ?? "running"];
  const Icon = look.icon;
  return (
    <span
      className={`inline-flex h-6 items-center gap-1 rounded-full px-2 text-xs font-medium ${look.chip}`}
    >
      <Icon
        aria-hidden="true"
        className={`size-3.5 ${outcome === null ? "animate-spin" : ""}`}
      />
      {look.label}
    </span>
  );
}

/**
 * One Run in a list, the whole row a link to its transcript. In a narrow slot it is three
 * lines; in a wide one it is a line of columns (it asks its own width, not the window's).
 */
export function RunRow({ run, hue }: { run: Run; hue: number }) {
  const duration = runDuration(run);
  const look = outcomeLooks[run.outcome ?? "running"];

  return (
    <li className="@container border-b border-border last:border-b-0">
      <Link
        to={runPath(run.team, run.id)}
        className="flex min-h-11 flex-col gap-1.5 px-4 py-3 hover:bg-muted @3xl:grid @3xl:grid-cols-12 @3xl:items-center @3xl:gap-x-4"
      >
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1 @3xl:contents">
          <span className="flex min-w-0 items-center gap-2 @3xl:order-2 @3xl:col-span-3">
            <span className="truncate font-medium">{run.agent}</span>
            <TeamChip hue={asTeamHue(hue)} name={run.team} />
          </span>
          <time
            dateTime={run.started_at}
            className="text-xs text-muted-foreground tabular-nums @3xl:order-4 @3xl:col-span-2"
          >
            {runStarted(run)}
          </time>
        </div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 @3xl:contents">
          <span className="@3xl:order-1 @3xl:col-span-2">
            <OutcomeChip outcome={run.outcome} />
          </span>
          <span className="text-muted-foreground tabular-nums @3xl:order-5 @3xl:col-span-1">
            <span className="sr-only">Duration </span>
            {duration ?? "Running"}
          </span>
          <span className="text-muted-foreground tabular-nums @3xl:order-6 @3xl:col-span-1">
            <span className="sr-only">Cost </span>
            {runCost(run)}
          </span>
        </div>
        <p className="truncate text-muted-foreground @3xl:order-3 @3xl:col-span-3">
          {run.error ?? look.means}
        </p>
      </Link>
    </li>
  );
}
