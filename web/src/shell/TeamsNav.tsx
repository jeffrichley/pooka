import { NavLink } from "react-router";
import type { Teams } from "@/api/teams";
import { LoadingState } from "@/components/empty-state";
import { asTeamHue, TeamChip } from "@/components/team-chip";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

/** The look of a link in the Teams list: a 44px row, the current one filled. */
function rowClass({ isActive }: { isActive: boolean }) {
  return cn(
    "flex min-h-11 items-center gap-2 rounded-md px-3 text-sm",
    isActive ? "bg-muted font-medium" : "hover:bg-muted",
  );
}

/** Where a Team lives in the app. */
export function teamPath(name: string): string {
  return `/teams/${encodeURIComponent(name)}`;
}

/**
 * The Teams list with the places around it: the inbox, each Team on its chip, new Team,
 * Secrets and Workspace settings. A sidebar from 768px, a drawer under it.
 */
export function TeamsNav({
  teams,
  onRetry,
  onNavigate,
}: {
  teams: Teams;
  onRetry: () => void;
  /** Called when a link is followed, so a drawer can close. */
  onNavigate?: () => void;
}) {
  const followed = onNavigate === undefined ? {} : { onClick: onNavigate };

  return (
    <nav aria-label="Workspace" className="flex flex-col gap-4 p-3">
      <NavLink to="/" end className={rowClass} {...followed}>
        Inbox
      </NavLink>

      <section aria-labelledby="teams-heading" className="flex flex-col gap-1">
        <h2
          id="teams-heading"
          className="px-3 text-xs font-medium text-muted-foreground"
        >
          Teams
        </h2>
        {teams.status === "loading" && <LoadingState label="Loading Teams" />}
        {teams.status === "error" && (
          <div className="flex flex-col items-start gap-2 px-3 py-2">
            <p>Couldn&apos;t load Teams</p>
            <Button onClick={onRetry}>Try again</Button>
          </div>
        )}
        {teams.status === "ready" && teams.teams.length === 0 && (
          <p className="px-3 py-2 text-muted-foreground">No Teams yet</p>
        )}
        {teams.status === "ready" && (
          <ul className="flex flex-col gap-1">
            {teams.teams.map((team) => (
              <li key={team.id}>
                <NavLink
                  to={teamPath(team.name)}
                  className={rowClass}
                  {...followed}
                >
                  <TeamChip hue={asTeamHue(team.hue)} name={team.name} />
                </NavLink>
              </li>
            ))}
          </ul>
        )}
        <NavLink to="/new-team" className={rowClass} {...followed}>
          New Team
        </NavLink>
      </section>

      <ul className="flex flex-col gap-1">
        <li>
          <NavLink to="/secrets" className={rowClass} {...followed}>
            Secrets
          </NavLink>
        </li>
        <li>
          <NavLink to="/settings" className={rowClass} {...followed}>
            Workspace settings
          </NavLink>
        </li>
      </ul>
    </nav>
  );
}
