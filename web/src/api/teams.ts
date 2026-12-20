import { useEffect, useState } from "react";
import { api } from "./client";
import type { components } from "./schema";

export type TeamSummary = components["schemas"]["TeamSummary"];

/** What `/api/teams` has said so far. */
export type Teams =
  | { status: "loading" }
  | { status: "ready"; teams: TeamSummary[] }
  | { status: "error" };

/** The Workspace's Teams, and a way to ask again after a failure. */
export function useTeams(): { teams: Teams; reload: () => void } {
  const [teams, setTeams] = useState<Teams>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let current = true;
    api.GET("/api/teams").then(
      ({ data }) => {
        if (!current) return;
        setTeams(
          data === undefined
            ? { status: "error" }
            : { status: "ready", teams: data },
        );
      },
      () => {
        if (current) setTeams({ status: "error" });
      },
    );
    return () => {
      current = false;
    };
  }, [attempt]);

  return {
    teams,
    reload: () => {
      setTeams({ status: "loading" });
      setAttempt((count) => count + 1);
    },
  };
}
