import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import {
  decidedDecision,
  expiredDecision,
  galleryNow,
  longDecision,
  noticeFixtures,
  timedDecision,
  timedLongDecision,
  waitingDecision,
} from "@/gallery/fixtures/decisions";
import { manualClock } from "@/lib/clock";
import {
  DecisionCard,
  type DecisionChoice,
  type DecisionData,
  type DecisionState,
} from "./decision-card";
import { formatTimeLeft } from "./format";
import { NoticeCard } from "./notice-card";

function openDecision(
  decision: DecisionData,
  state: DecisionState = "waiting",
  chosen?: DecisionChoice,
) {
  const clock = manualClock(galleryNow);
  const onChoose = vi.fn();
  render(
    <DecisionCard
      decision={decision}
      state={state}
      clock={clock}
      chosen={chosen}
      onChoose={onChoose}
    />,
  );
  return { clock, onChoose };
}

const sendAnswer = () => screen.getByRole("button", { name: "Send answer" });

// --- waiting -----------------------------------------------------------------------

test("a waiting Decision shows its question, its Agent and Team, and that it is your turn", () => {
  openDecision(waitingDecision);

  expect(
    screen.getByRole("article", { name: waitingDecision.question }),
  ).toBeVisible();
  expect(screen.getByText(waitingDecision.agent)).toBeVisible();
  expect(screen.getByText(waitingDecision.team.name)).toBeVisible();
  expect(screen.getByText("Your turn")).toBeVisible();
  expect(screen.getByText(waitingDecision.context ?? "")).toBeVisible();
});

test("the options are a radio group with Other always last", () => {
  openDecision(waitingDecision);

  const radios = screen.getAllByRole("radio");

  expect(radios).toHaveLength(waitingDecision.options.length + 1);
  expect(radios.at(-1)).toHaveAccessibleName(/Other/);
  expect(radios.at(0)).toHaveAccessibleName(/30 days/);
});

test("evidence is drawn by the Block components", () => {
  openDecision(waitingDecision);

  expect(screen.getByText(/different things/)).toBeVisible();
  expect(screen.getByText("Page A")).toBeVisible();
  expect(screen.getByText("policy/refunds.md")).toBeVisible();
});

test("picking an option sends nothing, and Send answer then emits that option", async () => {
  const user = userEvent.setup();
  const { onChoose } = openDecision(waitingDecision);
  expect(sendAnswer()).toBeDisabled();

  await user.click(screen.getByRole("radio", { name: /14 days/ }));

  expect(onChoose).not.toHaveBeenCalled();
  await user.click(sendAnswer());
  expect(onChoose).toHaveBeenCalledExactlyOnceWith({
    decision_id: waitingDecision.id,
    choice: { type: "option", option_id: "fourteen" },
  });
});

test("Other opens a text area, and Send answer waits for text, then emits it", async () => {
  const user = userEvent.setup();
  const { onChoose } = openDecision(waitingDecision);
  expect(screen.queryByRole("textbox")).toBeNull();

  await user.click(screen.getByRole("radio", { name: /Other/ }));

  expect(sendAnswer()).toBeDisabled();
  await user.type(screen.getByRole("textbox"), "  Say 30 days  ");
  expect(sendAnswer()).toBeEnabled();
  await user.click(sendAnswer());
  expect(onChoose).toHaveBeenCalledExactlyOnceWith({
    decision_id: waitingDecision.id,
    choice: { type: "other", text: "Say 30 days" },
  });
});

test("Other with only spaces cannot be sent", async () => {
  const user = userEvent.setup();
  openDecision(waitingDecision);

  await user.click(screen.getByRole("radio", { name: /Other/ }));
  await user.type(screen.getByRole("textbox"), "   ");

  expect(sendAnswer()).toBeDisabled();
});

test("a picked option the caller starts with is selected", () => {
  openDecision(waitingDecision, "waiting", {
    type: "option",
    option_id: "thirty",
  });

  expect(screen.getByRole("radio", { name: /30 days/ })).toBeChecked();
  expect(sendAnswer()).toBeEnabled();
});

test("long text wraps inside the card instead of widening it", () => {
  openDecision(longDecision);

  expect(screen.getByText(/^Should I go ahead/)).toHaveClass("wrap-anywhere");
  expect(screen.getByRole("radio", { name: /Go ahead/ })).toBeVisible();
});

// --- timed -------------------------------------------------------------------------

test("a timed Decision counts down by its clock, and gives the exact expiry", () => {
  const { clock } = openDecision(timedDecision);

  expect(screen.getByText("4m 05s left")).toBeVisible();
  expect(screen.getByText(/Expires/).querySelector("time")).toHaveAttribute(
    "dateTime",
    timedDecision.expires_at,
  );

  act(() => {
    clock.advance(5_000);
  });

  expect(screen.getByText("4m 00s left")).toBeVisible();
});

test("time left shows hours and minutes above an hour", () => {
  openDecision(timedLongDecision);

  expect(screen.getByText("2h 15m left")).toBeVisible();
});

test("the countdown is not a live region", () => {
  openDecision(timedDecision);

  expect(screen.queryByRole("status")).toBeNull();
  expect(screen.queryByRole("timer")).toBeNull();
  expect(document.querySelector("[aria-live]")).toBeNull();
});

test("a timed Decision whose time runs out turns expired and stops asking", () => {
  const { clock } = openDecision(timedDecision);

  act(() => {
    clock.advance(4 * 60_000 + 5_000);
  });

  expect(screen.getByText("Expired")).toBeVisible();
  expect(screen.queryByRole("radio")).toBeNull();
  expect(screen.queryByRole("button", { name: "Send answer" })).toBeNull();
});

test("time left rounds up and never goes below zero", () => {
  expect(formatTimeLeft(1)).toBe("1s");
  expect(formatTimeLeft(59_000)).toBe("59s");
  expect(formatTimeLeft(3_599_000)).toBe("59m 59s");
  expect(formatTimeLeft(-5_000)).toBe("0s");
});

// --- sending, not sent -------------------------------------------------------------

test("while sending, the answer is kept, pending, and nothing can be changed or sent again", async () => {
  const user = userEvent.setup();
  const { onChoose } = openDecision(waitingDecision, "sending", {
    type: "option",
    option_id: "thirty",
  });

  expect(screen.getByRole("radio", { name: /30 days/ })).toBeChecked();
  expect(screen.getByRole("radio", { name: /14 days/ })).toBeDisabled();
  const pending = screen.getByRole("button", {
    name: "Send answer",
    busy: true,
  });
  await user.click(pending);
  expect(onChoose).not.toHaveBeenCalled();
});

test("when it did not send, the answer is kept and Try again emits it once more", async () => {
  const user = userEvent.setup();
  const { onChoose } = openDecision(waitingDecision, "not_sent", {
    type: "option",
    option_id: "thirty",
  });

  expect(screen.getByRole("alert")).toBeVisible();
  expect(screen.getByRole("radio", { name: /30 days/ })).toBeChecked();
  await user.click(screen.getByRole("button", { name: "Try again" }));

  expect(onChoose).toHaveBeenCalledExactlyOnceWith({
    decision_id: waitingDecision.id,
    choice: { type: "option", option_id: "thirty" },
  });
});

// --- decided, expired --------------------------------------------------------------

test("a decided Decision shows the chosen option and when, and offers nothing to answer", () => {
  openDecision(decidedDecision, "decided", {
    type: "option",
    option_id: "thirty",
  });

  expect(screen.getByText("Decided")).toBeVisible();
  expect(screen.getByText(/You chose/).parentElement).toHaveTextContent(
    "30 days",
  );
  expect(screen.getByText(/Answered/).querySelector("time")).toHaveAttribute(
    "dateTime",
    decidedDecision.answered_at,
  );
  expect(screen.queryByRole("radio")).toBeNull();
  expect(screen.queryByRole("button", { name: /send/i })).toBeNull();
});

test("a decided Decision answered with Other shows the words", () => {
  openDecision(decidedDecision, "decided", {
    type: "other",
    text: "Say 30 days",
  });

  expect(screen.getByText(/You chose/).parentElement).toHaveTextContent(
    "Other: Say 30 days",
  );
});

test("a decided Decision keeps its evidence folded under Evidence", async () => {
  const user = userEvent.setup();
  openDecision(decidedDecision, "decided", {
    type: "option",
    option_id: "thirty",
  });
  const details = screen.getByText("Evidence").closest("details");

  expect(details).not.toHaveAttribute("open");
  await user.click(screen.getByText("Evidence"));

  expect(details).toHaveAttribute("open");
  expect(within(details as HTMLElement).getByText("Page A")).toBeVisible();
});

test("an expired Decision says when, and folds the options away", () => {
  openDecision(expiredDecision, "expired");

  expect(screen.getByText("Expired", { selector: "span" })).toBeVisible();
  expect(screen.getByText(/Expired/, { selector: "p" })).toBeVisible();
  expect(screen.queryByRole("radio")).toBeNull();
  expect(screen.queryByRole("button", { name: /send/i })).toBeNull();
});

// --- notice ------------------------------------------------------------------------

function openNotice(read: boolean) {
  const fixture = noticeFixtures[0];
  if (fixture === undefined) throw new Error("no notice fixture");
  render(<NoticeCard notice={fixture.notice} read={read} />);
  return fixture.notice;
}

test("an unread Notice says it is unread, and carries its message", () => {
  const notice = openNotice(false);

  expect(screen.getByText(/Unread/)).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: /Unread.*/ })).toHaveTextContent(
    notice.title,
  );
  expect(screen.getByText(notice.message)).toBeVisible();
});

test("a read Notice does not say unread", () => {
  const notice = openNotice(true);

  expect(screen.queryByText(/Unread/)).toBeNull();
  expect(screen.getByRole("heading", { name: notice.title })).toBeVisible();
});

test("a Notice has nothing to answer", () => {
  openNotice(false);

  expect(screen.queryByRole("button")).toBeNull();
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(screen.queryByRole("radio")).toBeNull();
});
