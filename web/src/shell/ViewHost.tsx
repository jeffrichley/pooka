import type { ReactNode } from "react";
import type { Person } from "@/api/me";
import type { TeamSummary, Teams } from "@/api/teams";
import { EmptyState } from "@/components/empty-state";
import { noTeamEmpty, runTranscriptEmpty, type Copy } from "./copy";
import { RunsView } from "@/runs/RunsView";
import { RunTranscript } from "@/runs/RunTranscript";
import { InboxFrame } from "./frames";
import type { SlotName, ViewId } from "./layout";
import {
  TeamSettingsView,
  TeamViewFrame,
  WorkspaceSettingsView,
} from "./screens";
import { TeamsNav } from "./TeamsNav";

/** What a view is shown with. A slot gives every view the same things. */
export interface ViewProps {
  slot: SlotName;
  /** The Team a Team view shows: the open Team, or the last one chatted with. */
  team: TeamSummary | undefined;
  /** The Team the address is in, if any: Settings follow it, and are the Workspace's outside one. */
  openTeam: TeamSummary | undefined;
  /** The Run the address is on, if any: a Run transcript in a slot shows it. */
  runId?: string | undefined;
  teams: Teams;
  person: Person;
  reloadTeams: () => void;
}

function inFrame(copy: Copy): ReactNode {
  return (
    <div className="rounded-lg border border-border bg-card text-card-foreground">
      <EmptyState {...copy} />
    </div>
  );
}

/** A Team's view, or the reason there is none to show. */
function teamView(
  props: ViewProps,
  show: (team: TeamSummary) => ReactNode,
): ReactNode {
  if (props.team === undefined) return inFrame(noTeamEmpty);
  return show(props.team);
}

/**
 * Every view by its id: the one place a view is wired to a slot. A view such as the Run
 * transcript drops in by replacing its entry here.
 */
const views: Record<ViewId, (props: ViewProps) => ReactNode> = {
  teams: ({ teams, reloadTeams }) => (
    <TeamsNav teams={teams} onRetry={reloadTeams} />
  ),
  inbox: ({ slot }) => <InboxFrame headingLevel={slot === "centre" ? 1 : 2} />,
  page: (props) => teamView(props, () => <TeamViewFrame view="page" />),
  chat: (props) => teamView(props, () => <TeamViewFrame view="chat" />),
  lists: (props) => teamView(props, () => <TeamViewFrame view="lists" />),
  runs: (props) =>
    teamView(props, (team) => <RunsView team={team.name} hue={team.hue} />),
  changelog: (props) =>
    teamView(props, () => <TeamViewFrame view="changelog" />),
  "run-transcript": ({ team, runId }) =>
    team === undefined || runId === undefined ? (
      inFrame(runTranscriptEmpty)
    ) : (
      <RunTranscript runId={runId} hue={team.hue} team={team.name} />
    ),
  settings: ({ slot, openTeam, person }) =>
    openTeam === undefined ? (
      <WorkspaceSettingsView
        person={person}
        section={undefined}
        headingLevel={slot === "centre" ? 1 : 2}
      />
    ) : (
      <TeamSettingsView
        team={openTeam}
        section={undefined}
        headingLevel={slot === "centre" ? 2 : 3}
      />
    ),
};

/** Whether a view belongs to a Team, so a slot outside a Team needs a Team to switch. */
export const teamViewIds: readonly ViewId[] = [
  "page",
  "chat",
  "lists",
  "runs",
  "changelog",
];

/** One view, drawn into a slot. */
export function ViewHost({ view, ...props }: ViewProps & { view: ViewId }) {
  return views[view](props);
}
