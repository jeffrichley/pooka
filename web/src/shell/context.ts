import { useOutletContext } from "react-router";
import type { Person } from "@/api/me";
import type { Teams } from "@/api/teams";

/** What the shell hands every screen inside it. */
export interface ShellContext {
  person: Person;
  teams: Teams;
  reloadTeams: () => void;
}

export function useShell(): ShellContext {
  return useOutletContext<ShellContext>();
}
