import { useEffect, useRef } from "react";
import { NavLink, useLocation } from "react-router";
import { cn } from "@/lib/utils";
import { teamViewLabels, teamViews } from "./copy";
import { teamPath } from "./TeamsNav";

/**
 * A Team's views as tabs. On a phone the bar scrolls sideways, and the open tab is
 * brought into it.
 */
export function TeamTabs({ team }: { team: string }) {
  const bar = useRef<HTMLUListElement>(null);
  const { pathname } = useLocation();

  useEffect(() => {
    const list = bar.current;
    const open = list?.querySelector<HTMLElement>('[aria-current="page"]');
    if (list === null || open === null || open === undefined) return;
    list.scrollLeft =
      open.offsetLeft - list.clientWidth / 2 + open.clientWidth / 2;
  }, [pathname]);

  return (
    <nav aria-label="Team views" className="border-b border-border">
      <ul ref={bar} className="no-scrollbar flex overflow-x-auto">
        {teamViews.map((view) => (
          <li key={view} className="shrink-0">
            <NavLink
              to={`${teamPath(team)}/${view}`}
              className={({ isActive }) =>
                cn(
                  "-mb-px inline-flex min-h-11 items-center border-b-2 px-4 text-sm font-medium hover:border-border",
                  isActive
                    ? "border-foreground text-foreground"
                    : "border-transparent text-muted-foreground",
                )
              }
            >
              {teamViewLabels[view]}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  );
}
