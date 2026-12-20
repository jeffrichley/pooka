import {
  Link,
  Navigate,
  Outlet,
  useOutletContext,
  useParams,
} from "react-router";
import type { Person } from "@/api/me";
import type { TeamSummary } from "@/api/teams";
import { EmptyState, ErrorState, LoadingState } from "@/components/empty-state";
import { useShell } from "./context";
import {
  newTeamEmpty,
  secretsEmpty,
  teamSections,
  teamViewEmpty,
  workspaceSections,
  type TeamView,
} from "./copy";
import { Facts, InboxFrame, ScreenFrame } from "./frames";
import { SettingsFrame } from "./SettingsFrame";
import { TeamTabs } from "./TeamTabs";
import { teamPath } from "./TeamsNav";

export function Inbox() {
  return <InboxFrame />;
}

export function Secrets() {
  return <ScreenFrame title="Secrets" empty={secretsEmpty} />;
}

export function NewTeam() {
  return <ScreenFrame title="New Team" empty={newTeamEmpty} />;
}

export function WorkspaceSettings() {
  const { person } = useShell();
  const { section } = useParams();
  return <WorkspaceSettingsView person={person} section={section} />;
}

/** Workspace settings, wherever they sit: the centre, or a side slot. */
export function WorkspaceSettingsView({
  person,
  section,
  headingLevel = 1,
}: {
  person: Person;
  section: string | undefined;
  headingLevel?: 1 | 2 | 3;
}) {
  return (
    <SettingsFrame
      title="Workspace settings"
      headingLevel={headingLevel}
      base="/settings"
      sections={workspaceSections}
      links={[
        {
          label: "Gallery",
          to: "/gallery",
          description:
            "Every component in every state, at phone and laptop width.",
        },
      ]}
      selected={section}
      content={{
        general: <Facts items={[["Signed in as", person.subject]]} />,
      }}
    />
  );
}

/** A Team's own screen: its name, its tabs, and the open view below them. */
export function TeamScreen() {
  const { teams, reloadTeams, chatSlotShown } = useShell();
  const { team: name = "" } = useParams();

  if (teams.status === "loading") return <LoadingState label="Loading Team" />;
  if (teams.status === "error") {
    return (
      <ErrorState
        title="Couldn't load Teams"
        description="The Workspace didn't answer. Check that it's running, then try again."
        onRetry={reloadTeams}
      />
    );
  }
  const team = teams.teams.find((candidate) => candidate.name === name);
  if (team === undefined) {
    return (
      <div className="flex flex-col items-center gap-2">
        <EmptyState
          title="No such Team"
          description="This Workspace has no Team of that name."
        />
        <Link to="/" className="inline-flex min-h-11 items-center underline">
          Back to the inbox
        </Link>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      <header className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold">{team.name}</h1>
        <p className="text-muted-foreground">
          Lead: {team.lead} · {String(team.agents.length)}{" "}
          {team.agents.length === 1 ? "Agent" : "Agents"}
        </p>
      </header>
      <TeamTabs team={team.name} hidden={chatSlotShown ? ["chat"] : []} />
      <Outlet context={team} />
    </div>
  );
}

export function TeamIndex() {
  return <Navigate to="page" replace />;
}

/** One of a Team's views that has nothing on it yet. */
export function TeamViewFrame({
  view,
}: {
  view: Exclude<TeamView, "settings">;
}) {
  return (
    <div className="rounded-lg border border-border bg-card text-card-foreground">
      <EmptyState {...teamViewEmpty[view]} />
    </div>
  );
}

export function TeamSettings() {
  const team = useOutletContext<TeamSummary>();
  const { section } = useParams();
  return <TeamSettingsView team={team} section={section} />;
}

/** A Team's settings, wherever they sit: the centre, or a side slot. */
export function TeamSettingsView({
  team,
  section,
  headingLevel = 2,
}: {
  team: TeamSummary;
  section: string | undefined;
  headingLevel?: 1 | 2 | 3;
}) {
  return (
    <SettingsFrame
      title="Team settings"
      headingLevel={headingLevel}
      base={`${teamPath(team.name)}/settings`}
      sections={teamSections}
      selected={section}
      content={{
        general: (
          <Facts
            items={[
              ["Name", team.name],
              ["Lead", team.lead],
              ["Agents", team.agents.join(", ")],
              ["Version", String(team.version)],
            ]}
          />
        ),
      }}
    />
  );
}
