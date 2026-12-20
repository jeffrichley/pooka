import type { Loaded, Run } from "@/api/runs";
import { useTeamRuns } from "@/api/runs";
import { EmptyState, ErrorState, LoadingState } from "@/components/empty-state";
import { teamViewEmpty } from "@/shell/copy";
import { RunRow } from "./run-row";

/** A Team's Runs as rows in a card, or the state that stands in for them. */
export function RunList({
  runs,
  hue,
  onRetry,
}: {
  runs: Loaded<Run[]>;
  hue: number;
  onRetry: () => void;
}) {
  return (
    <div className="rounded-lg border border-border bg-card text-card-foreground">
      {runs.status === "loading" && (
        <LoadingState label="Loading the Runs list" />
      )}
      {(runs.status === "error" || runs.status === "missing") && (
        <ErrorState
          title="Couldn't load Runs"
          description="The Workspace didn't answer. Check that it's running, then try again."
          onRetry={onRetry}
        />
      )}
      {runs.status === "ready" && runs.data.length === 0 && (
        <EmptyState {...teamViewEmpty.runs} />
      )}
      {runs.status === "ready" && runs.data.length > 0 && (
        <ul aria-label="Runs">
          {runs.data.map((run) => (
            <RunRow key={run.id} run={run} hue={hue} />
          ))}
        </ul>
      )}
    </div>
  );
}

/** The Runs tab: this Team's Runs, from the API, newest first. */
export function RunsView({ team, hue }: { team: string; hue: number }) {
  const { loaded, reload } = useTeamRuns(team);
  return <RunList runs={loaded} hue={hue} onRetry={reload} />;
}
