import {
  Check,
  Clock as ClockIcon,
  LoaderCircle,
  TimerOff,
} from "lucide-react";
import { useId, useState, type ReactNode } from "react";
import { Blocks, type AnyBlock } from "@/blocks/blocks";
import { asTeamHue, TeamChip } from "@/components/team-chip";
import { Button } from "@/components/ui/button";
import { useNow, type Clock } from "@/lib/clock";
import { cn } from "@/lib/utils";
import { formatTimeLeft, formatWhen } from "./format";

/** What the Person picked: one of the options, or their own words. */
export type DecisionChoice =
  { type: "option"; option_id: string } | { type: "other"; text: string };

/** What choosing reports: which Decision, and what was picked. */
export interface DecisionAnswer {
  decision_id: string;
  choice: DecisionChoice;
}

export interface DecisionData {
  id: string;
  /** The Agent that asked, in its own words ("I"). */
  agent: string;
  team: { name: string; hue: number };
  question: string;
  /** One line that helps answer. */
  context?: string;
  /** What the Person needs to answer, drawn as Blocks. */
  evidence: readonly AnyBlock[];
  options: readonly { id: string; label: string }[];
  /** When it stops being answerable (ISO 8601). A Decision with one is timed. */
  expires_at?: string;
  /** When it was answered (ISO 8601), for a decided Decision. */
  answered_at?: string;
}

/**
 * Where the Decision stands. `sending` and `not_sent` are the Person's answer on its way
 * and failing to arrive. Timed is not a state of its own: it is a waiting Decision with
 * `expires_at`.
 */
export type DecisionState =
  "waiting" | "sending" | "not_sent" | "decided" | "expired";

interface Pick {
  /** An option's index, or `"other"`. */
  at: number | "other" | null;
  text: string;
}

function pickFrom(
  decision: DecisionData,
  chosen: DecisionChoice | undefined,
): Pick {
  if (chosen === undefined) return { at: null, text: "" };
  if (chosen.type === "other") return { at: "other", text: chosen.text };
  const index = decision.options.findIndex(
    (option) => option.id === chosen.option_id,
  );
  return { at: index < 0 ? null : index, text: "" };
}

/** What a pick amounts to as an answer, or nothing while nothing is picked. */
function choiceOf(
  decision: DecisionData,
  pick: Pick,
): DecisionChoice | undefined {
  if (pick.at === "other") return { type: "other", text: pick.text.trim() };
  const option = pick.at === null ? undefined : decision.options[pick.at];
  return option === undefined
    ? undefined
    : { type: "option", option_id: option.id };
}

/** An option's number, in mono: a solid tile once it is picked. */
function OptionNumber({ n, picked }: { n: number; picked: boolean }) {
  return (
    <span
      aria-hidden
      className={cn(
        "inline-flex size-6 shrink-0 items-center justify-center rounded-sm font-mono text-xs tabular-nums",
        picked
          ? "bg-primary text-primary-foreground"
          : "bg-muted text-muted-foreground",
      )}
    >
      {n}
    </span>
  );
}

const chip =
  "inline-flex h-6 items-center gap-1.5 rounded-full px-2 text-xs font-medium tabular-nums";

function StatusChip({ children, tone }: { children: ReactNode; tone: string }) {
  return <span className={cn(chip, tone)}>{children}</span>;
}

/**
 * A Decision: the question, its evidence as Blocks, and the options. Choosing is two taps:
 * pick (or write an "Other"), then Send answer. Only Send answer calls `onChoose`.
 * Time comes from `clock`, never from the system, so a timed Decision counts down as the
 * clock does and expires when it reaches `expires_at`.
 */
export function DecisionCard({
  decision,
  state,
  clock,
  chosen,
  onChoose,
}: {
  decision: DecisionData;
  state: DecisionState;
  clock: Clock;
  /** The option picked to begin with, or the one a decided Decision was answered with. */
  chosen?: DecisionChoice | undefined;
  onChoose: (answer: DecisionAnswer) => void;
}) {
  const now = useNow(clock);
  const name = useId();
  const [pick, setPick] = useState<Pick>(() => pickFrom(decision, chosen));

  const expiresAt =
    decision.expires_at === undefined
      ? undefined
      : new Date(decision.expires_at).getTime();
  const timeLeft = expiresAt === undefined ? undefined : expiresAt - now;
  const open =
    state === "waiting" || state === "sending" || state === "not_sent";
  // A Decision that was open when its time ran out is expired, whatever the caller says.
  const expired =
    state === "expired" || (open && timeLeft !== undefined && timeLeft <= 0);
  const answering = open && !expired;
  const sending = state === "sending" && answering;

  const otherAt = decision.options.length;
  const picked = choiceOf(decision, pick);
  const canSend =
    picked !== undefined && (picked.type === "option" || picked.text !== "");

  let status: ReactNode;
  if (expired) {
    status = (
      <StatusChip tone="bg-muted text-foreground">
        <TimerOff aria-hidden className="size-3.5" />
        Expired
      </StatusChip>
    );
  } else if (state === "decided") {
    status = (
      <StatusChip tone="bg-muted text-foreground">
        <Check aria-hidden className="size-3.5" />
        Decided
      </StatusChip>
    );
  } else if (timeLeft !== undefined) {
    status = (
      <StatusChip tone="bg-warning/10 text-warning">
        <ClockIcon aria-hidden className="size-3.5" />
        {formatTimeLeft(timeLeft)} left
      </StatusChip>
    );
  } else {
    status = (
      <StatusChip tone="bg-primary text-primary-foreground">
        Your turn
      </StatusChip>
    );
  }

  const questionId = `${name}-question`;
  const send = () => {
    if (picked === undefined || !canSend) return;
    onChoose({ decision_id: decision.id, choice: picked });
  };

  return (
    <div className="@container">
      <article
        aria-labelledby={questionId}
        className={cn(
          "flex flex-col gap-4 rounded-lg border bg-card p-4 text-card-foreground md:p-5",
          answering ? "border-primary" : "border-border",
        )}
      >
        <header className="flex flex-wrap items-center gap-2">
          <span className="font-medium">{decision.agent}</span>
          <TeamChip
            hue={asTeamHue(decision.team.hue)}
            name={decision.team.name}
          />
          <span className="ml-auto">{status}</span>
        </header>
        <div className="grid gap-4 @4xl:grid-cols-5 @4xl:gap-6">
          <div className="flex min-w-0 flex-col gap-4 @4xl:col-span-3">
            <p
              id={questionId}
              className="text-base font-semibold wrap-anywhere"
            >
              {decision.question}
            </p>
            {(decision.context !== undefined ||
              (answering && decision.expires_at !== undefined)) && (
              <p className="text-muted-foreground wrap-anywhere">
                {decision.context}
                {answering && decision.expires_at !== undefined && (
                  <>
                    {decision.context !== undefined && " "}
                    Expires{" "}
                    <time dateTime={decision.expires_at}>
                      {formatWhen(decision.expires_at)}
                    </time>
                    .
                  </>
                )}
              </p>
            )}
            <Evidence evidence={decision.evidence} folded={!answering} />
          </div>
          <div className="flex min-w-0 flex-col gap-4 @4xl:col-span-2">
            {answering && (
              <>
                <fieldset
                  disabled={sending}
                  className="flex min-w-0 flex-col gap-2"
                >
                  <legend className="sr-only">Your answer</legend>
                  {decision.options.map((option, index) => (
                    <OptionRow
                      key={option.id}
                      name={name}
                      n={index + 1}
                      picked={pick.at === index}
                      onPick={() => {
                        setPick({ at: index, text: pick.text });
                      }}
                    >
                      {option.label}
                    </OptionRow>
                  ))}
                  <OptionRow
                    name={name}
                    n={otherAt + 1}
                    picked={pick.at === "other"}
                    onPick={() => {
                      setPick({ at: "other", text: pick.text });
                    }}
                  >
                    Other
                  </OptionRow>
                  {pick.at === "other" && (
                    <textarea
                      aria-label="Your own answer"
                      value={pick.text}
                      rows={3}
                      onChange={(event) => {
                        setPick({ at: "other", text: event.target.value });
                      }}
                      className="min-h-24 w-full rounded-md border border-input bg-card p-3 text-base"
                    />
                  )}
                </fieldset>
                {state === "not_sent" && (
                  <p role="alert" className="text-destructive">
                    Your answer didn't send.
                  </p>
                )}
                <Button
                  variant="primary"
                  disabled={!canSend}
                  aria-busy={sending || undefined}
                  aria-disabled={sending || undefined}
                  onClick={() => {
                    if (!sending) send();
                  }}
                  className="w-full"
                >
                  {sending && (
                    <LoaderCircle aria-hidden className="size-4 animate-spin" />
                  )}
                  {state === "not_sent" ? "Try again" : "Send answer"}
                </Button>
              </>
            )}
            {state === "decided" && !expired && (
              <Answered
                decision={decision}
                pick={pick}
                options={decision.options}
              />
            )}
            {expired && (
              <p className="text-muted-foreground">
                {decision.expires_at === undefined ? (
                  "This Decision expired."
                ) : (
                  <>
                    Expired{" "}
                    <time dateTime={decision.expires_at}>
                      {formatWhen(decision.expires_at)}
                    </time>
                    .
                  </>
                )}
              </p>
            )}
          </div>
        </div>
      </article>
    </div>
  );
}

/** Evidence as Blocks. Once the Decision is closed it folds under "Evidence". */
function Evidence({
  evidence,
  folded,
}: {
  evidence: readonly AnyBlock[];
  folded: boolean;
}) {
  if (evidence.length === 0) return null;
  if (!folded) return <Blocks blocks={evidence} />;
  return (
    <details>
      <summary className="inline-flex min-h-11 cursor-pointer items-center font-medium underline md:pointer-fine:min-h-9">
        Evidence
      </summary>
      <div className="pt-2">
        <Blocks blocks={evidence} />
      </div>
    </details>
  );
}

/** What a decided Decision was answered with, with a tick and when. */
function Answered({
  decision,
  pick,
  options,
}: {
  decision: DecisionData;
  pick: Pick;
  options: DecisionData["options"];
}) {
  const label =
    pick.at === "other"
      ? `Other: ${pick.text}`
      : pick.at === null
        ? undefined
        : options[pick.at]?.label;
  return (
    <div className="flex flex-col gap-2">
      <p className="flex items-start gap-3 rounded-md border border-border bg-muted p-3 wrap-anywhere">
        <Check aria-hidden className="mt-0.5 size-4 shrink-0" />
        <span>
          <span className="sr-only">You chose: </span>
          {label}
        </span>
      </p>
      {decision.answered_at !== undefined && (
        <p className="text-muted-foreground">
          Answered{" "}
          <time dateTime={decision.answered_at}>
            {formatWhen(decision.answered_at)}
          </time>
          .
        </p>
      )}
    </div>
  );
}

/** One option: at least 44px tall, a number, an `input` edge, and orange once picked. */
function OptionRow({
  name,
  n,
  picked,
  onPick,
  children,
}: {
  name: string;
  n: number;
  picked: boolean;
  onPick: () => void;
  children: ReactNode;
}) {
  return (
    <label
      className={cn(
        "flex min-h-11 cursor-pointer items-start gap-3 rounded-md border px-3 py-2.5 has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-ring has-disabled:cursor-default",
        picked ? "border-primary bg-primary/8" : "border-input",
      )}
    >
      <input
        type="radio"
        name={name}
        checked={picked}
        onChange={onPick}
        className="sr-only"
      />
      <OptionNumber n={n} picked={picked} />
      <span className="min-w-0 pt-px text-base wrap-anywhere">{children}</span>
    </label>
  );
}
