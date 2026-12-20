/** The copy for each empty screen (DESIGN.md, Voice). */
export interface EmptyStateFixture {
  id: string;
  title: string;
  description?: string;
}

export const emptyStates: readonly EmptyStateFixture[] = [
  {
    id: "no-decisions",
    title: "No Decisions waiting",
    description: "Agents ask here when they need you.",
  },
  {
    id: "no-notices",
    title: "No Notices",
    description: "Agents post here when there's something to know.",
  },
  {
    id: "no-runs",
    title: "No Runs yet",
    description: "The first one shows here when an Agent starts.",
  },
  { id: "empty-list", title: "Nothing on this List" },
];

export const loadingLabel = "Loading Runs";

export const loadError = {
  title: "Couldn't load Runs",
  description:
    "The Workspace didn't answer. Check that it's running, then try again.",
};
