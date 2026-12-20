import {
  useEffect,
  useRef,
  useState,
  type ReactNode,
  type SyntheticEvent,
} from "react";
import { Link, useSearchParams } from "react-router";
import { Blocks, BlockView } from "@/blocks/blocks";
import { EmptyState, ErrorState, LoadingState } from "@/components/empty-state";
import { SignedOutScreen, UnreachableScreen } from "@/components/signed-out";
import { TeamChip } from "@/components/team-chip";
import { cn } from "@/lib/utils";
import {
  brokenImage,
  buttonsFixtures,
  buttonsWithDestructive,
  diffFixtures,
  hostileBlock,
  imageFixtures,
  keyValueFixtures,
  linkFixtures,
  markdownFixtures,
  tableFixtures,
  unknownBlock,
  type BlockFixture,
} from "./fixtures/blocks";
import {
  teamViewLabels,
  teamSections,
  workspaceSections,
  newTeamEmpty,
  secretsEmpty,
  teamViews,
} from "@/shell/copy";
import { InboxFrame, ScreenFrame } from "@/shell/frames";
import { SettingsFrame } from "@/shell/SettingsFrame";
import { TeamTabs } from "@/shell/TeamTabs";
import { TeamsNav } from "@/shell/TeamsNav";
import { TeamViewFrame } from "@/shell/screens";
import { RunList } from "@/runs/RunsView";
import { RunHeader, TranscriptStates } from "@/runs/RunTranscript";
import { ToolCall } from "@/runs/tool-call";
import { research, shellTeams } from "./fixtures/shell";
import {
  everyRun,
  longCall,
  runningEvents,
  runningRun,
  runsByOutcome,
  transcriptEvents,
} from "./fixtures/runs";
import { emptyStates, loadError, loadingLabel } from "./fixtures/states";
import { workspaceAddress } from "./fixtures/screens";
import { teamChips } from "./fixtures/teams";
import {
  decisionFixtures,
  galleryClock,
  noticeFixtures,
} from "./fixtures/decisions";
import { DecisionCard } from "@/cards/decision-card";
import { NoticeCard } from "@/cards/notice-card";
import {
  gallerySectionIds,
  galleryWidths,
  type GallerySectionId,
} from "./section-ids";

type Width = (typeof galleryWidths)[number];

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

function blockStates(fixtures: readonly BlockFixture[]) {
  return fixtures.map((fixture) => (
    <State key={fixture.block.id} name={fixture.state}>
      <div className="p-4">
        <BlockView block={fixture.block} />
      </div>
    </State>
  ));
}

/** A state of a whole screen: the screen sits in the card with a little room. */
function Frame({ name, children }: { name: string; children: ReactNode }) {
  return (
    <State name={name}>
      <div className="p-4">{children}</div>
    </State>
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
  "markdown-block": {
    title: "Markdown Block",
    render: () => blockStates(markdownFixtures),
  },
  "key-value-block": {
    title: "Key-value Block",
    render: () => blockStates(keyValueFixtures),
  },
  "link-block": {
    title: "Link Block",
    render: () => blockStates(linkFixtures),
  },
  "table-block": {
    title: "Table Block",
    render: () => blockStates(tableFixtures),
  },
  "diff-block": {
    title: "Diff Block",
    render: () => blockStates(diffFixtures),
  },
  "image-block": {
    title: "Image Block",
    render: () => (
      <>
        {blockStates(imageFixtures)}
        <State name="broken">
          <div className="p-4">
            <BlockView block={brokenImage} />
          </div>
        </State>
      </>
    ),
  },
  "buttons-block": {
    title: "Buttons Block",
    render: () => (
      <>
        {blockStates(buttonsFixtures)}
        <State name="disabled">
          <div className="p-4">
            <BlockView
              block={buttonsWithDestructive}
              buttons={{ disabled: true, onAction: noop }}
            />
          </div>
        </State>
        <State name="pending">
          <div className="p-4">
            <BlockView
              block={buttonsWithDestructive}
              buttons={{ pendingAction: "approve", onAction: noop }}
            />
          </div>
        </State>
      </>
    ),
  },
  "unknown-block": {
    title: "Unknown kind",
    render: () => (
      <State name="A kind this app doesn't know">
        <div className="p-4">
          <Blocks blocks={[unknownBlock]} />
        </div>
      </State>
    ),
  },
  "hostile-block": {
    title: "Hostile content",
    render: () => (
      <State name="Markdown with a script, outside images and a javascript: link">
        <div className="p-4">
          <BlockView block={hostileBlock} />
        </div>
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
  "teams-nav": {
    title: "Teams list",
    render: () => (
      <>
        <Frame name="Teams, one per hue">
          <TeamsNav
            teams={{ status: "ready", teams: [...shellTeams] }}
            onRetry={noop}
          />
        </Frame>
        <Frame name="No Teams">
          <TeamsNav teams={{ status: "ready", teams: [] }} onRetry={noop} />
        </Frame>
        <Frame name="Loading">
          <TeamsNav teams={{ status: "loading" }} onRetry={noop} />
        </Frame>
        <Frame name="Error">
          <TeamsNav teams={{ status: "error" }} onRetry={noop} />
        </Frame>
      </>
    ),
  },
  inbox: {
    title: "Inbox",
    render: () => (
      <>
        <Frame name="Waiting">
          <InboxFrame headingLevel={3} />
        </Frame>
        <Frame name="All">
          <InboxFrame headingLevel={3} initialFilter="all" />
        </Frame>
      </>
    ),
  },
  "team-views": {
    title: "A Team's views",
    render: () => (
      <>
        <State name="Tab bar">
          <TeamTabs team={research.name} />
        </State>
        {teamViews
          .filter((view) => view !== "settings")
          .map((view) => (
            <State key={view} name={`${teamViewLabels[view]}, empty`}>
              <TeamViewFrame view={view} />
            </State>
          ))}
      </>
    ),
  },
  "settings-frames": {
    title: "Settings",
    render: () => (
      <>
        <Frame name="Workspace settings, the list">
          <SettingsFrame
            title="Workspace settings"
            base="/settings"
            sections={workspaceSections}
            selected={undefined}
            headingLevel={3}
          />
        </Frame>
        <Frame name="Team settings, a section open">
          <SettingsFrame
            title="Team settings"
            base="/teams/Research/settings"
            sections={teamSections}
            selected="tool-packs"
            headingLevel={3}
          />
        </Frame>
      </>
    ),
  },
  "other-frames": {
    title: "Secrets and new Team",
    render: () => (
      <>
        <Frame name="Secrets, empty">
          <ScreenFrame title="Secrets" empty={secretsEmpty} headingLevel={3} />
        </Frame>
        <Frame name="New Team from a Template, empty">
          <ScreenFrame title="New Team" empty={newTeamEmpty} headingLevel={3} />
        </Frame>
      </>
    ),
  },
  "run-row": {
    title: "Run row",
    render: () => (
      <>
        {everyRun.map((run) => (
          <State
            key={run.id}
            name={run.outcome === null ? "Running" : `Run, ${run.outcome}`}
          >
            <RunList
              runs={{ status: "ready", data: [run] }}
              hue={research.hue}
              onRetry={noop}
            />
          </State>
        ))}
        <State name="Runs, a Team's list">
          <RunList
            runs={{ status: "ready", data: [...everyRun] }}
            hue={research.hue}
            onRetry={noop}
          />
        </State>
        <State name="Runs, empty">
          <RunList
            runs={{ status: "ready", data: [] }}
            hue={research.hue}
            onRetry={noop}
          />
        </State>
        <State name="Runs, loading">
          <RunList
            runs={{ status: "loading" }}
            hue={research.hue}
            onRetry={noop}
          />
        </State>
        <State name="Runs, error">
          <RunList
            runs={{ status: "error" }}
            hue={research.hue}
            onRetry={noop}
          />
        </State>
      </>
    ),
  },
  transcript: {
    title: "Run transcript",
    render: () => (
      <>
        <State name="Header, succeeded">
          <RunHeader run={runsByOutcome.succeeded} hue={research.hue} />
        </State>
        <State name="Header, capped, with its error">
          <RunHeader run={runsByOutcome.capped} hue={research.hue} />
        </State>
        <State name="Header, running">
          <RunHeader run={runningRun} hue={research.hue} />
        </State>
        <State name="Messages and tool calls">
          <TranscriptStates
            transcript={{ status: "ready", data: [...transcriptEvents] }}
            agent={runsByOutcome.succeeded.agent}
            running={false}
            onRetry={noop}
          />
        </State>
        <State name="Tool call, running">
          <TranscriptStates
            transcript={{ status: "ready", data: [...runningEvents] }}
            agent={runningRun.agent}
            running
            onRetry={noop}
          />
        </State>
        <State name="Tool call, open, with overflow">
          <div className="p-4">
            <ToolCall event={longCall} running={false} open />
          </div>
        </State>
        <State name="Transcript, empty">
          <TranscriptStates
            transcript={{ status: "ready", data: [] }}
            agent="reader"
            running={false}
            onRetry={noop}
          />
        </State>
        <State name="Transcript, loading">
          <TranscriptStates
            transcript={{ status: "loading" }}
            agent="reader"
            running={false}
            onRetry={noop}
          />
        </State>
        <State name="Transcript, error">
          <TranscriptStates
            transcript={{ status: "error" }}
            agent="reader"
            running={false}
            onRetry={noop}
          />
        </State>
      </>
    ),
  },
  "decision-card": {
    title: "Decision card",
    render: () =>
      decisionFixtures.map((fixture) => (
        <div key={fixture.name} className="flex flex-col gap-2">
          <h3 className="text-sm font-medium text-muted-foreground">
            {fixture.name}
          </h3>
          <DecisionCard
            decision={fixture.decision}
            state={fixture.state}
            clock={galleryClock}
            chosen={fixture.chosen}
            onChoose={noop}
          />
        </div>
      )),
  },
  "notice-card": {
    title: "Notice card",
    render: () =>
      noticeFixtures.map((fixture) => (
        <div key={fixture.name} className="flex flex-col gap-2">
          <h3 className="text-sm font-medium text-muted-foreground">
            {fixture.name}
          </h3>
          <NoticeCard notice={fixture.notice} read={fixture.read} />
        </div>
      )),
  },
};

/** Where the gallery starts: the preview width that matches the window. */
function startWidth(): Width {
  return globalThis.innerWidth >= 1280 ? 1280 : 390;
}

/** Every section, in the page order the browser check also uses. */
function GallerySections() {
  return (
    <main className="flex flex-col gap-10 p-4">
      <h1 className="sr-only">Gallery preview</h1>
      {gallerySectionIds.map((id) => (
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
    </main>
  );
}

/**
 * The gallery's sections in a frame of the chosen width. A box that only narrows would leave
 * breakpoints such as `md:` following the real window; a frame is its own viewport, so
 * they answer to 390px like a real phone. It is the app's own page (`?frame`), so it is
 * same-origin, and it follows the OS's mode like any other page.
 */
function PreviewFrame({ width }: { width: Width }) {
  const [height, setHeight] = useState(800);
  const watching = useRef<ResizeObserver | null>(null);

  useEffect(
    () => () => {
      watching.current?.disconnect();
    },
    [],
  );

  /** Once the frame has loaded, grow it to fit its page, so it never scrolls inside. */
  function followContent(event: SyntheticEvent<HTMLIFrameElement>) {
    watching.current?.disconnect();
    const page = event.currentTarget.contentDocument;
    if (page === null) return;
    const observer = new ResizeObserver(() => {
      setHeight(page.documentElement.scrollHeight);
    });
    observer.observe(page.body);
    watching.current = observer;
  }

  return (
    <iframe
      title={`Preview at ${String(width)}px`}
      src="/gallery?frame"
      width={width}
      height={height}
      onLoad={followContent}
      className="mx-auto block border-0"
    />
  );
}

/** Every component in every state, at a chosen width, in the OS's own mode. */
export function Gallery() {
  const [params] = useSearchParams();
  const [width, setWidth] = useState<Width>(startWidth);

  if (params.has("frame")) return <GallerySections />;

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
          {galleryWidths.map((option) => (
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
        <PreviewFrame width={width} />
      </div>
    </main>
  );
}
