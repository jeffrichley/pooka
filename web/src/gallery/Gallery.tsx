import { useState, type ReactNode } from "react";
import { Link } from "react-router";
import { EmptyState, ErrorState, LoadingState } from "@/components/empty-state";
import { SignedOutScreen, UnreachableScreen } from "@/components/signed-out";
import { TeamChip } from "@/components/team-chip";
import { cn } from "@/lib/utils";
import { emptyStates, loadError, loadingLabel } from "./fixtures/states";
import { workspaceAddress } from "./fixtures/screens";
import { teamChips } from "./fixtures/teams";
import type { GallerySectionId } from "./section-ids";

const widths = [390, 1280] as const;
type Width = (typeof widths)[number];

const noop = () => undefined;

function State({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-2">
      <h3 className="text-sm font-medium text-muted-foreground">{name}</h3>
      <div className="rounded-lg border border-border bg-card text-card-foreground">
        {children}
      </div>
    </div>
  );
}

const sections: Record<
  GallerySectionId,
  { title: string; render: () => ReactNode }
> = {
  "empty-state": {
    title: "Empty state",
    render: () => (
      <>
        {emptyStates.map((fixture) => (
          <State key={fixture.id} name={`Empty: ${fixture.id}`}>
            <EmptyState
              title={fixture.title}
              {...(fixture.description !== undefined && {
                description: fixture.description,
              })}
            />
          </State>
        ))}
        <State name="Loading">
          <LoadingState label={loadingLabel} />
        </State>
        <State name="Error">
          <ErrorState {...loadError} onRetry={noop} />
        </State>
      </>
    ),
  },
  "team-chip": {
    title: "Team chip",
    render: () => (
      <State name="Each hue">
        <ul className="flex flex-wrap gap-3 p-4">
          {teamChips.map((team) => (
            <li key={team.hue}>
              <TeamChip hue={team.hue} name={team.name} />
            </li>
          ))}
        </ul>
      </State>
    ),
  },
  "signed-out": {
    title: "Signed-out screen",
    render: () => (
      <>
        <State name="Signed out">
          <SignedOutScreen
            address={workspaceAddress}
            onSignIn={noop}
            headingLevel={3}
            className="min-h-96"
          />
        </State>
        <State name="Can't reach Pooka">
          <UnreachableScreen
            address={workspaceAddress}
            onRetry={noop}
            headingLevel={3}
            className="min-h-96"
          />
        </State>
      </>
    ),
  },
};

const order = Object.keys(sections) as GallerySectionId[];

/** Where the gallery starts: the preview width that matches the window. */
function startWidth(): Width {
  return globalThis.innerWidth >= 1280 ? 1280 : 390;
}

/** Every component in every state, at a chosen width, in the OS's own mode. */
export function Gallery() {
  const [width, setWidth] = useState<Width>(startWidth);

  return (
    <main className="flex flex-col gap-6 p-4 md:p-8">
      <header className="flex flex-col gap-3">
        <Link
          to="/settings"
          className="inline-flex min-h-11 items-center underline"
        >
          Workspace settings
        </Link>
        <h1 className="text-2xl font-semibold">Gallery</h1>
        <div role="group" aria-label="Preview width" className="flex gap-2">
          {widths.map((option) => (
            <button
              key={option}
              type="button"
              aria-pressed={width === option}
              onClick={() => {
                setWidth(option);
              }}
              className={cn(
                "inline-flex min-h-11 items-center rounded-full border border-border px-4 text-sm font-medium md:pointer-fine:min-h-9",
                width === option
                  ? "bg-foreground text-background"
                  : "bg-card text-foreground hover:bg-muted",
              )}
            >
              {option}px
            </button>
          ))}
        </div>
      </header>
      <div
        role="region"
        aria-label="Preview"
        tabIndex={0}
        className="overflow-x-auto rounded-lg border border-border"
      >
        <div
          className={cn(
            "@container mx-auto flex flex-col gap-10 p-4",
            width === 390 ? "w-97.5" : "w-320",
          )}
        >
          {order.map((id) => (
            <section
              key={id}
              id={id}
              aria-labelledby={`${id}-title`}
              className="flex flex-col gap-4"
            >
              <h2 id={`${id}-title`} className="text-xl font-semibold">
                {sections[id].title}
              </h2>
              {sections[id].render()}
            </section>
          ))}
        </div>
      </div>
    </main>
  );
}
