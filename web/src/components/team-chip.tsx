/** A Team's hue, 1 to 6: the lowest not yet used when the Team is created. */
export type TeamHue = 1 | 2 | 3 | 4 | 5 | 6;

/** A hue as the API sends it (any whole number) made into one the chip draws, 1 to 6. */
export function asTeamHue(hue: number): TeamHue {
  return (((((hue - 1) % 6) + 6) % 6) + 1) as TeamHue;
}

// Tailwind reads class names as written, so each hue spells its classes out in full.
const hueClasses: Record<TeamHue, { chip: string; square: string }> = {
  1: { chip: "bg-team-1/10 text-team-1", square: "bg-team-1" },
  2: { chip: "bg-team-2/10 text-team-2", square: "bg-team-2" },
  3: { chip: "bg-team-3/10 text-team-3", square: "bg-team-3" },
  4: { chip: "bg-team-4/10 text-team-4", square: "bg-team-4" },
  5: { chip: "bg-team-5/10 text-team-5", square: "bg-team-5" },
  6: { chip: "bg-team-6/10 text-team-6", square: "bg-team-6" },
};

/** A Team's name in its hue. The name is always there: colour never works alone. */
export function TeamChip({ hue, name }: { hue: TeamHue; name: string }) {
  const classes = hueClasses[hue];
  return (
    <span
      className={`inline-flex h-6 items-center gap-1.5 rounded-full px-2 text-xs font-medium ${classes.chip}`}
    >
      <span
        aria-hidden="true"
        className={`size-2 rounded-sm ${classes.square}`}
      />
      {name}
    </span>
  );
}
