import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import {
  emptyStates,
  loadError,
  loadingLabel,
} from "@/gallery/fixtures/states";
import { workspaceAddress } from "@/gallery/fixtures/screens";
import { teamChips } from "@/gallery/fixtures/teams";
import { EmptyState, ErrorState, LoadingState } from "./empty-state";
import { SignedOutScreen, UnreachableScreen } from "./signed-out";
import { asTeamHue, TeamChip } from "./team-chip";

test.each(teamChips)("the Team chip for hue $hue shows its name", (team) => {
  render(<TeamChip hue={team.hue} name={team.name} />);

  expect(screen.getByText(team.name)).toBeVisible();
});

test.each(emptyStates)(
  "the empty state $id shows its title and its sentence",
  (fixture) => {
    const { container } = render(
      <EmptyState
        title={fixture.title}
        {...(fixture.description !== undefined && {
          description: fixture.description,
        })}
      />,
    );

    expect(container).toHaveTextContent(
      `${fixture.title}${fixture.description ?? ""}`,
    );
  },
);

test("the loading state is one status with a label", () => {
  render(<LoadingState label={loadingLabel} />);

  expect(screen.getByRole("status", { name: loadingLabel })).toBeVisible();
});

test("the error state says what failed and retries on request", async () => {
  const user = userEvent.setup();
  const onRetry = vi.fn();
  render(<ErrorState {...loadError} onRetry={onRetry} />);

  expect(screen.getByText(loadError.title)).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Try again" }));

  expect(onRetry).toHaveBeenCalledOnce();
});

test("the signed-out screen shows the Workspace and signs in on request", async () => {
  const user = userEvent.setup();
  const onSignIn = vi.fn();
  render(<SignedOutScreen address={workspaceAddress} onSignIn={onSignIn} />);

  expect(
    screen.getByRole("heading", { level: 1, name: /signed out/i }),
  ).toBeVisible();
  expect(screen.getByText(workspaceAddress)).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Sign in" }));

  expect(onSignIn).toHaveBeenCalledOnce();
});

test("the unreachable screen retries on request", async () => {
  const user = userEvent.setup();
  const onRetry = vi.fn();
  render(<UnreachableScreen address={workspaceAddress} onRetry={onRetry} />);

  expect(screen.getByRole("heading", { name: /can.t reach/i })).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Try again" }));

  expect(onRetry).toHaveBeenCalledOnce();
});

test("a screen can take a lower heading level to sit inside a page", () => {
  render(
    <SignedOutScreen
      address={workspaceAddress}
      onSignIn={vi.fn()}
      headingLevel={3}
    />,
  );

  expect(
    screen.getByRole("heading", { level: 3, name: /signed out/i }),
  ).toBeVisible();
});

test.each([
  [1, 1],
  [6, 6],
  [7, 1],
  [8, 2],
  [0, 6],
])("a hue of %i is drawn as hue %i", (given, drawn) => {
  expect(asTeamHue(given)).toBe(drawn);
});
