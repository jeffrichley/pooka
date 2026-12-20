import type { TeamHue } from "@/components/team-chip";

export interface TeamChipFixture {
  hue: TeamHue;
  name: string;
}

/** One Team per hue, in the order hues are given out. */
export const teamChips: readonly TeamChipFixture[] = [
  { hue: 1, name: "Research" },
  { hue: 2, name: "Writing" },
  { hue: 3, name: "Planning" },
  { hue: 4, name: "Support" },
  { hue: 5, name: "Finance" },
  { hue: 6, name: "Household" },
];
