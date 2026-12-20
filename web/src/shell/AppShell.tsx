import { Menu, PanelLeft, PanelRight, X } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  Link,
  Outlet,
  useMatch,
  useNavigate,
  useOutletContext,
} from "react-router";
import type { Person } from "@/api/me";
import { useTeams } from "@/api/teams";
import type { ShellContext } from "./context";
import {
  currentView,
  fitWidths,
  shownViews,
  teamLayout,
  visibleSides,
  widthLimit,
  withView,
  workspaceLayout,
  type Layout,
  type SideSlot,
  type SlotName,
  type SlotView,
} from "./layout";
import { selectClass, Slots } from "./Slots";
import { useSlotPrefs } from "./slot-prefs";
import { teamPath, TeamsNav } from "./TeamsNav";
import { useMode, useWindowWidth } from "./use-mode";
import { teamViewIds, ViewHost } from "./ViewHost";

const toggleClass =
  "inline-flex size-11 items-center justify-center rounded-md hover:bg-muted md:pointer-fine:size-9";

/** The button at one end of the top bar that opens and closes a side slot. */
function SlotToggle({
  side,
  expanded,
  onToggle,
}: {
  side: SideSlot;
  expanded: boolean;
  onToggle: (button: HTMLElement) => void;
}) {
  const Icon = side === "left" ? PanelLeft : PanelRight;
  return (
    <button
      type="button"
      aria-label={side === "left" ? "Left slot" : "Right slot"}
      aria-expanded={expanded}
      onClick={(event) => {
        onToggle(event.currentTarget);
      }}
      className={toggleClass}
    >
      <Icon aria-hidden="true" className="size-5" />
    </button>
  );
}

/** The top bar. It keeps a place for the Live now strip and today's spend (hidden until
 * Runs are watched live), so adding them later doesn't reshuffle the app. From 768px it
 * also has a button for each side slot, at its own end. */
function TopBar({
  drawerOpen,
  onOpenTeams,
  slots,
}: {
  drawerOpen: boolean;
  onOpenTeams: () => void;
  /** From 768px: whether each side slot is showing, and how to toggle it. */
  slots?: {
    expanded: Record<SideSlot, boolean>;
    onToggle: (side: SideSlot, button: HTMLElement) => void;
  };
}) {
  return (
    <header className="sticky top-0 z-10 border-b border-border bg-background pt-safe">
      <div className="flex min-h-14 items-center gap-2 px-4 md:min-h-12">
        {slots === undefined ? (
          <button
            type="button"
            aria-label="Teams"
            aria-haspopup="dialog"
            aria-expanded={drawerOpen}
            onClick={onOpenTeams}
            className="-ml-3 inline-flex size-11 items-center justify-center rounded-md hover:bg-muted"
          >
            <Menu aria-hidden="true" className="size-5" />
          </button>
        ) : (
          <SlotToggle
            side="left"
            expanded={slots.expanded.left}
            onToggle={(button) => {
              slots.onToggle("left", button);
            }}
          />
        )}
        <Link
          to="/"
          className="inline-flex min-h-11 items-center text-lg font-semibold"
        >
          Pooka
        </Link>
        <div hidden data-testid="top-bar-live-now" className="ml-auto" />
        {slots !== undefined && (
          <div className="ml-auto flex items-center">
            <SlotToggle
              side="right"
              expanded={slots.expanded.right}
              onToggle={(button) => {
                slots.onToggle("right", button);
              }}
            />
          </div>
        )}
      </div>
    </header>
  );
}

/** The Teams list as a drawer, for a phone. */
function TeamsDrawer({
  children,
  onClose,
}: {
  children: ReactNode;
  onClose: () => void;
}) {
  const panel = useRef<HTMLDivElement>(null);

  useEffect(() => {
    // Take focus on open, and give it back to whatever had it (the menu button) on close.
    const before = document.activeElement;
    panel.current?.focus();
    return () => {
      if (before instanceof HTMLElement) before.focus();
    };
  }, []);

  return (
    <div className="fixed inset-0 z-20 md:hidden">
      <button
        type="button"
        aria-hidden="true"
        tabIndex={-1}
        onClick={onClose}
        className="absolute inset-0 bg-background/80"
      />
      <div
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-label="Teams"
        tabIndex={-1}
        onKeyDown={(event) => {
          if (event.key === "Escape") onClose();
        }}
        className="absolute inset-y-0 left-0 flex w-72 max-w-full flex-col overflow-y-auto border-r border-border bg-card pb-safe pl-safe pt-safe"
      >
        <div className="flex justify-end px-3 pt-2">
          <button
            type="button"
            aria-label="Close Teams"
            onClick={onClose}
            className="inline-flex size-11 items-center justify-center rounded-md hover:bg-muted"
          >
            <X aria-hidden="true" className="size-5" />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

/**
 * Everything around a screen: the top bar and the slots. Under 768px that is one column,
 * with the Teams list in a drawer. From 768px the screen sits in the centre slot, with the
 * left and right slots beside it as the open Team's Layout says (`layout.ts`).
 */
export function AppShell() {
  const person = useOutletContext<Person>();
  const { teams, reload } = useTeams();
  const mode = useMode();
  const navigate = useNavigate();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const { prefs, setWidth, setOpen } = useSlotPrefs();
  // Rearranged Layouts last for the session: a reload restores each Team's default.
  const [layouts, setLayouts] = useState<Record<string, Layout>>({});
  const [overlay, setOverlay] = useState<SideSlot | null>(null);
  const [lastTeam, setLastTeam] = useState<string | undefined>(undefined);

  const openName = useMatch("/teams/:team/*")?.params.team;
  const chatTab = useMatch("/teams/:team/chat")?.params.team;
  const runId = useMatch("/teams/:team/runs/:run")?.params.run;
  const all = teams.status === "ready" ? teams.teams : [];
  const openTeam = all.find((team) => team.name === openName);
  if (openTeam !== undefined && openTeam.name !== lastTeam) {
    setLastTeam(openTeam.name);
  }
  // The Team a Team view in a slot shows: the open one, or the last one chatted with.
  const slotTeam =
    openTeam ?? all.find((team) => team.name === lastTeam) ?? all[0];

  // The address says which Team's Layout applies, before the Teams have even loaded.
  const layoutKey = openName ?? "";
  const layout =
    layouts[layoutKey] ??
    (openName === undefined ? workspaceLayout : teamLayout);
  const open: Record<SideSlot, boolean> = {
    left: prefs.open.left ?? layout.open.left,
    right: prefs.open.right ?? layout.open.right,
  };
  const visible = visibleSides(mode, open, overlay);
  // The centre keeps its room: a side slot is held to what the window leaves it.
  const room = useWindowWidth();
  const widths = fitWidths(room, visible.docked, prefs.width);
  const maxWidths: Record<SideSlot, number> = {
    left: widthLimit("left", room, visible.docked, widths),
    right: widthLimit("right", room, visible.docked, widths),
  };
  const [opener, setOpener] = useState<HTMLElement | null>(null);
  const chatSlotShown =
    mode !== "phone" && shownViews(layout, visible).includes("chat");

  // There is never a second chat: with the chat slot showing, the Chat tab gives way to Runs.
  useEffect(() => {
    if (chatSlotShown && chatTab !== undefined) {
      void navigate(`${teamPath(chatTab)}/runs`, { replace: true });
    }
  }, [chatSlotShown, chatTab, navigate]);

  const context: ShellContext = {
    person,
    teams,
    reloadTeams: reload,
    chatSlotShown,
  };

  function toggle(side: SideSlot, button: HTMLElement) {
    setOpener(button);
    if (mode === "laptop") {
      setOpen(side, !open[side]);
    } else if (visible.docked.includes(side)) {
      setOpen(side, false);
    } else if (overlay === side) {
      setOverlay(null);
    } else if (visible.docked.length === 0) {
      setOpen(side, true);
    } else {
      setOverlay(side);
    }
  }

  function renderView(slot: SlotName, view: SlotView) {
    if (view === currentView) return <Outlet context={context} />;
    return (
      <ViewHost
        view={view}
        slot={slot}
        team={slotTeam}
        openTeam={openTeam}
        runId={runId}
        teams={teams}
        person={person}
        reloadTeams={reload}
      />
    );
  }

  /** Outside a Team, a slot's Team view shows the last Team chatted with, and it can change. */
  function renderTools(slot: SideSlot) {
    if (
      openTeam !== undefined ||
      slotTeam === undefined ||
      !teamViewIds.includes(layout[slot])
    ) {
      return null;
    }
    return (
      <select
        aria-label="Team"
        value={slotTeam.name}
        onChange={(event) => {
          setLastTeam(event.target.value);
        }}
        className={selectClass}
      >
        {all.map((team) => (
          <option key={team.id} value={team.name}>
            {team.name}
          </option>
        ))}
      </select>
    );
  }

  if (mode !== "phone") {
    return (
      <div className="flex h-dvh flex-col">
        <TopBar
          drawerOpen={false}
          onOpenTeams={() => undefined}
          slots={{
            expanded: {
              left: visible.docked.includes("left") || overlay === "left",
              right: visible.docked.includes("right") || overlay === "right",
            },
            onToggle: toggle,
          }}
        />
        <Slots
          layout={layout}
          visible={visible}
          widths={widths}
          maxWidths={maxWidths}
          onWidth={(side, width) => {
            setWidth(side, Math.min(width, maxWidths[side]));
          }}
          opener={opener}
          onView={(slot, view) => {
            setLayouts((current) => ({
              ...current,
              [layoutKey]: withView(layout, slot, view),
            }));
          }}
          onCloseOverlay={() => {
            setOverlay(null);
          }}
          renderView={renderView}
          renderTools={renderTools}
        />
      </div>
    );
  }

  return (
    <div className="flex min-h-dvh flex-col pr-safe pl-safe">
      <TopBar
        drawerOpen={drawerOpen}
        onOpenTeams={() => {
          setDrawerOpen(true);
        }}
      />
      <div className="min-w-0 flex-1 pb-safe">
        <main className="p-4">
          <Outlet context={context} />
        </main>
      </div>
      {drawerOpen && (
        <TeamsDrawer
          onClose={() => {
            setDrawerOpen(false);
          }}
        >
          <TeamsNav
            teams={teams}
            onRetry={reload}
            onNavigate={() => {
              setDrawerOpen(false);
            }}
          />
        </TeamsDrawer>
      )}
    </div>
  );
}
