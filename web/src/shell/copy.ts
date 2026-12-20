/** What a screen with nothing on it says (DESIGN.md, Voice): a title and one sentence. */
export interface Copy {
  title: string;
  description: string;
}

/** A Team's views, in tab order. */
export const teamViews = [
  "page",
  "chat",
  "lists",
  "runs",
  "changelog",
  "settings",
] as const;

export type TeamView = (typeof teamViews)[number];

export const teamViewLabels: Record<TeamView, string> = {
  page: "Page",
  chat: "Chat",
  lists: "Lists",
  runs: "Runs",
  changelog: "Changelog",
  settings: "Settings",
};

/** The empty state of each Team view that is not Settings, which is a list of sections. */
export const teamViewEmpty: Record<Exclude<TeamView, "settings">, Copy> = {
  page: {
    title: "No Page yet",
    description:
      "A Page shows a Team's Lists, recent Runs and key figures. The Lead sets it up.",
  },
  chat: {
    title: "No messages yet",
    description:
      "Talk to the Lead here. It hears what you say to the other Agents too.",
  },
  lists: {
    title: "No Lists yet",
    description: "Agents add Lists as they find work to track.",
  },
  runs: {
    title: "No Runs yet",
    description: "The first one shows here when an Agent starts.",
  },
  changelog: {
    title: "No Changes yet",
    description: "Every edit to this Team is recorded here.",
  },
};

/** A slot that holds a Run transcript when no Run is open. */
export const runTranscriptEmpty: Copy = {
  title: "No Run open",
  description: "Pick a Run from a Team's Runs to read what the Agent did.",
};

/** A slot that holds one of a Team's views when there is no Team to show. */
export const noTeamEmpty: Copy = {
  title: "No Team open",
  description: "Open a Team to see its views here.",
};

export const inboxEmpty = {
  waiting: {
    title: "No Decisions waiting",
    description: "Agents ask here when they need you.",
  },
  all: {
    title: "Nothing in your inbox",
    description:
      "Agents ask here when they need you, and post here when there's something to know.",
  },
} as const satisfies Record<string, Copy>;

export const secretsEmpty: Copy = {
  title: "No Secrets saved",
  description:
    "Keys and tokens your Tool packs need are kept here, and never shown again.",
};

export const newTeamEmpty: Copy = {
  title: "No Templates yet",
  description:
    "A Template is a ready-made Team for one job. Pick one here to start a Team.",
};

/** A section of a settings screen: a left-nav entry, and the empty state of its content. */
export interface SettingsSection {
  id: string;
  label: string;
  empty: Copy;
}

export const workspaceSections: readonly SettingsSection[] = [
  {
    id: "general",
    label: "General",
    empty: {
      title: "Nothing to change here",
      description: "Your Workspace's name and time zone show here.",
    },
  },
  {
    id: "connections",
    label: "Connections",
    empty: {
      title: "No Connections",
      description: "Connect a service so Tool packs can use it.",
    },
  },
  {
    id: "spend",
    label: "Spend",
    empty: {
      title: "No spend yet",
      description: "Spend shows here once Agents have run.",
    },
  },
];

export const teamSections: readonly SettingsSection[] = [
  {
    id: "general",
    label: "General",
    empty: {
      title: "Nothing to change here",
      description: "The Team's name and its Agents show here.",
    },
  },
  {
    id: "tool-packs",
    label: "Tool packs",
    empty: {
      title: "No Tool packs mounted",
      description: "Tool packs give Agents their tools.",
    },
  },
  {
    id: "hard-lines",
    label: "Hard lines",
    empty: {
      title: "No Hard lines set",
      description: "Choose which tools ask you first, and which are allowed.",
    },
  },
];
