import { Link, useOutletContext, useParams } from "react-router";
import type { TeamSummary } from "@/api/teams";
import { teamPath } from "@/shell/TeamsNav";
import { RunsView } from "./RunsView";
import { RunTranscript } from "./RunTranscript";

/** The Runs tab: the Team's Runs. */
export function TeamRuns() {
  const team = useOutletContext<TeamSummary>();
  return <RunsView team={team.name} hue={team.hue} />;
}

/** A Run's own address: its transcript, under the Team it belongs to. */
export function TeamRun() {
  const team = useOutletContext<TeamSummary>();
  const { run = "" } = useParams();
  return (
    <div className="flex flex-col gap-3">
      <Link
        to={`${teamPath(team.name)}/runs`}
        className="inline-flex min-h-11 items-center self-start underline"
      >
        All Runs
      </Link>
      <RunTranscript runId={run} hue={team.hue} team={team.name} />
    </div>
  );
}
