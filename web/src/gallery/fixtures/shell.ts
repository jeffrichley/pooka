import type { TeamSummary } from "@/api/teams";

/** Teams as `/api/teams` lists them, one per hue, for the shell's gallery sections and tests. */
export const research: TeamSummary = {
  id: "t1",
  name: "Research",
  hue: 1,
  version: 1,
  lead: "lead",
  agents: ["lead", "reader"],
};

export const writing: TeamSummary = {
  id: "t2",
  name: "Writing",
  hue: 2,
  version: 3,
  lead: "editor",
  agents: ["editor"],
};

export const planning: TeamSummary = {
  id: "t3",
  name: "Planning",
  hue: 3,
  version: 1,
  lead: "lead",
  agents: ["lead", "scheduler", "scribe"],
};

export const shellTeams: readonly TeamSummary[] = [research, writing, planning];

/** The Person the shell's gallery sections are signed in as. */
export const shellPerson = {
  id: "p1",
  workspace_id: "w1",
  subject: "person@example.test",
};
