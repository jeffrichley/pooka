import { Menu, X } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, Outlet, useOutletContext } from "react-router";
import type { Person } from "@/api/me";
import { useTeams } from "@/api/teams";
import type { ShellContext } from "./context";
import { TeamsNav } from "./TeamsNav";

/** The top bar. It keeps a place for the Live now strip and today's spend (hidden until
 * Runs are watched live), so adding them later doesn't reshuffle the app. */
function TopBar({
  drawerOpen,
  onOpenTeams,
}: {
  drawerOpen: boolean;
  onOpenTeams: () => void;
}) {
  return (
    <header className="sticky top-0 z-10 border-b border-border bg-background pt-safe">
      <div className="flex min-h-14 items-center gap-2 px-4">
        <button
          type="button"
          aria-label="Teams"
          aria-haspopup="dialog"
          aria-expanded={drawerOpen}
          onClick={onOpenTeams}
          className="-ml-3 inline-flex size-11 items-center justify-center rounded-md hover:bg-muted md:hidden"
        >
          <Menu aria-hidden="true" className="size-5" />
        </button>
        <Link
          to="/"
          className="inline-flex min-h-11 items-center text-lg font-semibold"
        >
          Pooka
        </Link>
        <div hidden data-testid="top-bar-live-now" className="ml-auto" />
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
 * Everything around a screen: the top bar, and the Teams list as a sidebar from 768px or
 * a drawer under it. The centre is where the screen goes.
 */
export function AppShell() {
  const person = useOutletContext<Person>();
  const { teams, reload } = useTeams();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const context: ShellContext = { person, teams, reloadTeams: reload };

  return (
    <div className="flex min-h-dvh flex-col pr-safe pl-safe">
      <TopBar
        drawerOpen={drawerOpen}
        onOpenTeams={() => {
          setDrawerOpen(true);
        }}
      />
      <div className="flex min-w-0 flex-1">
        <aside className="hidden w-64 shrink-0 border-r border-border md:block">
          <div className="sticky top-14">
            <TeamsNav teams={teams} onRetry={reload} />
          </div>
        </aside>
        <div className="min-w-0 flex-1 pb-safe">
          <main className="p-4 md:p-8">
            <Outlet context={context} />
          </main>
        </div>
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
