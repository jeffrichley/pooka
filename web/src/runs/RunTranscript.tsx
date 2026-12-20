import type { Loaded, Run, TranscriptEvent } from "@/api/runs";
import { useRun, useTranscript } from "@/api/runs";
import { EmptyState, ErrorState, LoadingState } from "@/components/empty-state";
import { asTeamHue, TeamChip } from "@/components/team-chip";
import { runCost, runDuration, runStarted } from "./format";
import { OutcomeChip, outcomeLooks } from "./run-row";
import { ToolCall } from "./tool-call";

/** Who spoke: an Agent's messages carry its name, the rest say what they are. */
function speaker(role: string | null | undefined, agent: string): string {
  switch (role) {
    case "assistant":
      return agent;
    case "user":
      return "Input";
    case "system":
      return "System";
    default:
      return "Message";
  }
}

/** A Run's facts at the top of its transcript. */
export function RunHeader({ run, hue }: { run: Run; hue?: number }) {
  const duration = runDuration(run);
  const facts: [string, string][] = [
    ["Started", runStarted(run)],
    ["Duration", duration ?? "Still running"],
    ["Cost", runCost(run)],
    ["Turns", String(run.turns)],
  ];
  return (
    <header className="flex flex-col gap-3 p-4">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <h2 className="text-xl font-semibold">{run.agent}</h2>
        <OutcomeChip outcome={run.outcome} />
        {hue === undefined ? (
          <span className="text-muted-foreground">{run.team}</span>
        ) : (
          <TeamChip hue={asTeamHue(hue)} name={run.team} />
        )}
      </div>
      <dl className="grid grid-cols-2 gap-x-4 gap-y-2 @3xl:grid-cols-4">
        {facts.map(([label, value]) => (
          <div key={label} className="flex flex-col">
            <dt className="text-xs text-muted-foreground">{label}</dt>
            <dd className="tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
      {run.error !== null && (
        <p className="wrap-anywhere text-destructive">
          <span className="font-medium">Error: </span>
          {run.error}
        </p>
      )}
      {run.error === null && run.outcome !== null && (
        <p className="text-muted-foreground">
          {outcomeLooks[run.outcome].means}
        </p>
      )}
    </header>
  );
}

/** A Run's events in order: messages as plain text, each tool call as one line. */
export function TranscriptEvents({
  events,
  agent,
  running,
}: {
  events: readonly TranscriptEvent[];
  agent: string;
  running: boolean;
}) {
  return (
    <ol aria-label="Transcript" className="flex flex-col gap-3 p-4">
      {events.map((event, index) => (
        // Events have no id of their own; the transcript only ever grows at its end.
        <li key={index} className="min-w-0">
          {event.kind === "message" && (
            <div className="flex flex-col gap-0.5">
              <p className="text-xs font-medium text-muted-foreground">
                {speaker(event.role, agent)}
              </p>
              <p className="text-base wrap-anywhere whitespace-pre-wrap">
                {event.text}
              </p>
            </div>
          )}
          {(event.kind === "tool_call" || event.kind === "tool_result") && (
            <ToolCall event={event} running={running} />
          )}
          {event.kind === "result" && (
            <p className="text-muted-foreground">Run ended: {event.text}</p>
          )}
        </li>
      ))}
    </ol>
  );
}

/** What a Run's transcript shows while it loads, when it failed, or when it is empty. */
export function TranscriptStates({
  transcript,
  agent,
  running,
  onRetry,
}: {
  transcript: Loaded<TranscriptEvent[]>;
  agent: string;
  running: boolean;
  onRetry: () => void;
}) {
  switch (transcript.status) {
    case "loading":
      return <LoadingState label="Loading transcript" />;
    case "missing":
    case "error":
      return (
        <ErrorState
          title="Couldn't load the transcript"
          description="The Workspace didn't answer. Check that it's running, then try again."
          onRetry={onRetry}
        />
      );
    case "ready":
      return transcript.data.length === 0 ? (
        <EmptyState
          title="No transcript"
          description="This Run has no messages on record."
        />
      ) : (
        <TranscriptEvents
          events={transcript.data}
          agent={agent}
          running={running}
        />
      );
  }
}

/**
 * One Run's transcript, given only the Run's id: it fetches the Run and its transcript
 * itself, so it can sit in any slot or page. `hue` is the Team's, when the host knows it.
 */
export function RunTranscript({
  runId,
  hue,
  team,
}: {
  runId: string;
  hue?: number;
  /** The Team whose address this is, when the host has one: another Team's Run is not found there. */
  team?: string;
}) {
  const run = useRun(runId);
  const transcript = useTranscript(runId);

  return (
    <div className="@container rounded-lg border border-border bg-card text-card-foreground">
      {run.loaded.status === "loading" && <LoadingState label="Loading Run" />}
      {(run.loaded.status === "missing" ||
        (run.loaded.status === "ready" &&
          team !== undefined &&
          run.loaded.data.team !== team)) && (
        <EmptyState
          title="No such Run"
          description="This Workspace has no Run with that id."
        />
      )}
      {run.loaded.status === "error" && (
        <ErrorState
          title="Couldn't load the Run"
          description="The Workspace didn't answer. Check that it's running, then try again."
          onRetry={() => {
            run.reload();
            transcript.reload();
          }}
        />
      )}
      {run.loaded.status === "ready" &&
        (team === undefined || run.loaded.data.team === team) && (
          <>
            <RunHeader
              run={run.loaded.data}
              {...(hue !== undefined && { hue })}
            />
            <div className="border-t border-border">
              <TranscriptStates
                transcript={transcript.loaded}
                agent={run.loaded.data.agent}
                running={run.loaded.data.outcome === null}
                onRetry={transcript.reload}
              />
            </div>
          </>
        )}
    </div>
  );
}
