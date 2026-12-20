import { useOutletContext } from "react-router";
import type { Person } from "@/api/me";
import type { Teams } from "@/api/teams";

/** What the shell hands every screen inside it. */
export interface ShellContext {
  person: Person;
  teams: Teams;
  reloadTeams: () => void;
  /** Whether a slot on screen holds the chat, so a Team's Chat tab gives way. */
  chatSlotShown: boolean;
}

export function useShell(): ShellContext {
  return useOutletContext<ShellContext>();
}
