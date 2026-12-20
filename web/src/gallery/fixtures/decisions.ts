import type { Block } from "@/blocks/blocks";
import type {
  DecisionChoice,
  DecisionData,
  DecisionState,
} from "@/cards/decision-card";
import type { NoticeData } from "@/cards/notice-card";
import { manualClock, type Clock } from "@/lib/clock";

/** "Now" in the gallery and the tests: the clock stands here and the countdowns count from it. */
export const galleryNow = Date.parse("2026-03-04T09:00:00Z");

/** A clock that stays at `galleryNow`, so the gallery's countdowns are the same every time. */
export const galleryClock: Clock = manualClock(galleryNow);

/** An ISO time `ms` after `galleryNow`. */
function after(ms: number): string {
  return new Date(galleryNow + ms).toISOString();
}

const minute = 60_000;
const hour = 60 * minute;

const longWord = "unbroken".repeat(24);

/** The Blocks a Decision shows as evidence, one of three kinds. */
const evidence: readonly Block[] = [
  {
    id: "ev-note",
    type: "markdown",
    text: "I found **two** pages that say different things about the refund window.",
  },
  {
    id: "ev-facts",
    type: "key_value",
    items: [
      { key: "Page A", value: "30 days" },
      { key: "Page B", value: "14 days" },
    ],
  },
  {
    id: "ev-diff",
    type: "diff",
    path: "policy/refunds.md",
    patch: [
      "@@ -1,3 +1,3 @@",
      " # Refunds",
      "-Refunds are open for 14 days.",
      "+Refunds are open for 30 days.",
      " Ask support for help.",
    ].join("\n"),
  },
];

const research = { name: "Research", hue: 1 } as const;

/** A Decision with no deadline. */
export const waitingDecision: DecisionData = {
  id: "decision-waiting",
  agent: "Reader",
  team: research,
  question: "Which refund window should the help page say?",
  context: "The two pages disagree, and customers have asked about it twice.",
  evidence,
  options: [
    { id: "thirty", label: "30 days" },
    { id: "fourteen", label: "14 days" },
  ],
};

/** The same Decision with a deadline 4 minutes 5 seconds away. */
export const timedDecision: DecisionData = {
  ...waitingDecision,
  id: "decision-timed",
  expires_at: after(4 * minute + 5_000),
};

/** A deadline over an hour away, so the countdown shows hours and minutes. */
export const timedLongDecision: DecisionData = {
  ...waitingDecision,
  id: "decision-timed-long",
  expires_at: after(2 * hour + 15 * minute),
};

export const decidedDecision: DecisionData = {
  ...waitingDecision,
  id: "decision-decided",
  answered_at: after(-20 * minute),
};

export const expiredDecision: DecisionData = {
  ...waitingDecision,
  id: "decision-expired",
  expires_at: after(-10 * minute),
};

/** A question, options and an Other that all run on without a break. */
export const longDecision: DecisionData = {
  ...waitingDecision,
  id: "decision-long",
  question: `Should I go ahead with ${longWord} before the long weekend, or leave it until the whole Team has had time to read what I wrote? ${"I keep going. ".repeat(20)}`,
  context: `Context that is also long: ${longWord}`,
  evidence: [],
  options: [
    { id: "go", label: `Go ahead ${longWord}` },
    { id: "wait", label: "Wait. ".repeat(40) },
  ],
};

export interface DecisionFixture {
  /** The state the gallery names it by. */
  name: string;
  decision: DecisionData;
  state: DecisionState;
  chosen?: DecisionChoice;
}

/** Every state a Decision shows (DESIGN.md, Decision card). */
export const decisionFixtures: readonly DecisionFixture[] = [
  { name: "waiting", decision: waitingDecision, state: "waiting" },
  {
    name: "waiting, option picked",
    decision: waitingDecision,
    state: "waiting",
    chosen: { type: "option", option_id: "fourteen" },
  },
  {
    name: "waiting, Other picked",
    decision: waitingDecision,
    state: "waiting",
    chosen: { type: "other", text: "Say 30 days, and link the policy." },
  },
  { name: "timed", decision: timedDecision, state: "waiting" },
  {
    name: "timed, an hour or more left",
    decision: timedLongDecision,
    state: "waiting",
  },
  {
    name: "sending",
    decision: waitingDecision,
    state: "sending",
    chosen: { type: "option", option_id: "thirty" },
  },
  {
    name: "not sent",
    decision: waitingDecision,
    state: "not_sent",
    chosen: { type: "option", option_id: "thirty" },
  },
  {
    name: "decided",
    decision: decidedDecision,
    state: "decided",
    chosen: { type: "option", option_id: "thirty" },
  },
  {
    name: "decided, Other",
    decision: decidedDecision,
    state: "decided",
    chosen: { type: "other", text: "Say 30 days, and link the policy." },
  },
  { name: "expired", decision: expiredDecision, state: "expired" },
  { name: "overflow", decision: longDecision, state: "waiting" },
];

export interface NoticeFixture {
  name: string;
  notice: NoticeData;
  read: boolean;
}

const notice: NoticeData = {
  id: "notice-1",
  from: "Lead",
  team: research,
  title: "Weekly summary is ready",
  message: "Two Agents read 14 pages and wrote 3 notes. Nothing needs you.",
  sent_at: after(-3 * hour),
};

export const noticeFixtures: readonly NoticeFixture[] = [
  { name: "unread", notice, read: false },
  { name: "read", notice, read: true },
  {
    name: "unread, from Pooka",
    notice: {
      id: "notice-2",
      from: "Pooka",
      title: "Your Workspace was updated",
      message: "The new version fixed two bugs.",
      sent_at: after(-26 * hour),
    },
    read: false,
  },
  {
    name: "overflow",
    notice: {
      ...notice,
      id: "notice-3",
      title: `A title that runs on ${longWord}`,
      message: `${"A long message. ".repeat(30)}${longWord}`,
    },
    read: false,
  },
];
