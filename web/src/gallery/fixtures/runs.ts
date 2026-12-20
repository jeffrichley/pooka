import type { Outcome, Run, TranscriptEvent } from "@/api/runs";

/** A finished Run as `/api/runs/{run}` gives it; each fixture changes what makes it different. */
const base: Run = {
  id: "run-1",
  workspace_id: "w1",
  team: "Research",
  agent: "reader",
  wake_id: null,
  started_at: "2026-12-18T09:00:00Z",
  ended_at: "2026-12-18T09:03:05Z",
  outcome: "succeeded",
  model: "claude-sonnet-5-5",
  turns: 6,
  input_tokens: 1200,
  output_tokens: 340,
  cache_read_tokens: 0,
  cache_creation_tokens: 0,
  cost_usd: 0.0421,
  session_id: "session-1",
  compactions: 0,
  transcript: "runs/Research/run-1.jsonl",
  rate_limit_reset_at: null,
  error: null,
};

/** One Run per outcome, each a row of the Run row's gallery section. */
export const runsByOutcome: Record<Outcome, Run> = {
  succeeded: base,
  failed: {
    ...base,
    id: "run-2",
    outcome: "failed",
    ended_at: "2026-12-18T09:00:42Z",
    cost_usd: 0.0087,
    error: "The worker exited with code 1.",
  },
  interrupted: {
    ...base,
    id: "run-3",
    outcome: "interrupted",
    ended_at: "2026-12-18T09:12:00Z",
    error: "The server stopped while this Run was going.",
  },
  "rate-limited": {
    ...base,
    id: "run-4",
    outcome: "rate-limited",
    ended_at: "2026-12-18T09:00:09Z",
    cost_usd: 0,
    rate_limit_reset_at: "2026-12-18T10:00:00Z",
    error: "Rate limited until 10:00.",
  },
  capped: {
    ...base,
    id: "run-5",
    outcome: "capped",
    ended_at: "2026-12-18T10:00:00Z",
    cost_usd: 1.5,
    error: "Reached the turn cap of 40.",
  },
  refused: {
    ...base,
    id: "run-6",
    outcome: "refused",
    ended_at: "2026-12-18T09:00:04Z",
    cost_usd: 0.0031,
    error: "The model declined the work.",
  },
};

/** A Run still going: it has no end and no outcome. */
export const runningRun: Run = {
  ...base,
  id: "run-7",
  ended_at: null,
  outcome: null,
  cost_usd: 0,
};

/** A Run with the longest agent name, error and cost, to show the row holds. */
export const longRun: Run = {
  ...base,
  id: "run-8",
  agent: "a-very-long-agent-name-that-keeps-going-and-going",
  outcome: "failed",
  ended_at: "2026-12-18T11:02:00Z",
  cost_usd: 123.456,
  error:
    "The worker stopped because the tool pack answered with an error that is much longer than any row can show on one line.",
};

export const everyRun: readonly Run[] = [
  ...Object.values(runsByOutcome),
  runningRun,
  longRun,
];

/** A transcript: a message, a tool call that worked, one that failed, and the end. */
export const transcriptEvents: readonly TranscriptEvent[] = [
  {
    kind: "message",
    role: "user",
    text: "Check the reading list and summarise what is new.",
    is_error: false,
  },
  {
    kind: "message",
    role: "assistant",
    text: "I will read the list first.",
    is_error: false,
  },
  {
    kind: "tool_call",
    role: "assistant",
    tool: "Read",
    input: '{"file_path": "reading-list.md"}',
    result: "# Reading list\n- Paper A\n- Paper B",
    is_error: false,
  },
  {
    kind: "tool_call",
    role: "assistant",
    tool: "Bash",
    input:
      '{"command": "curl --fail https://example.test/papers/a.pdf --output papers/a.pdf --silent --show-error --location"}',
    result: "curl: (22) The requested URL returned error: 404",
    is_error: true,
  },
  {
    kind: "tool_result",
    role: "user",
    result: "A result whose call is not in the transcript.",
    is_error: false,
  },
  {
    kind: "message",
    role: "assistant",
    text: "Paper A is gone, so I summarised Paper B only.",
    is_error: false,
  },
  { kind: "result", text: "succeeded", is_error: false },
];

/** A transcript that has not finished: its last call has no result yet. */
export const runningEvents: readonly TranscriptEvent[] = [
  {
    kind: "message",
    role: "assistant",
    text: "Starting on the list.",
    is_error: false,
  },
  {
    kind: "tool_call",
    role: "assistant",
    tool: "Read",
    input: '{"file_path": "reading-list.md"}',
    is_error: false,
  },
];

/** A call whose input and output both overflow a line, for the wells that scroll. */
export const longCall: TranscriptEvent = {
  kind: "tool_call",
  role: "assistant",
  tool: "Grep",
  input: `{"pattern": "${"needle-".repeat(30)}"}`,
  result: Array.from(
    { length: 12 },
    (_, line) => `notes/${String(line)}.md:${"match ".repeat(30)}`,
  ).join("\n"),
  is_error: false,
};
