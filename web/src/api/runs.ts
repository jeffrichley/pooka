import { useCallback, useEffect, useState } from "react";
import { api } from "./client";
import type { components } from "./schema";

export type Run = components["schemas"]["Run"];
export type TranscriptEvent = components["schemas"]["TranscriptEvent"];
export type Outcome = NonNullable<Run["outcome"]>;

/** What a request has said so far. `missing` is a 404: this Workspace has no such thing. */
export type Loaded<T> =
  | { status: "loading" }
  | { status: "ready"; data: T }
  | { status: "missing" }
  | { status: "error" };

type Fetcher<T> = () => Promise<{ data?: T; response: Response }>;

/**
 * Ask once per `fetcher` (which changes only with what is asked for), and again when
 * `reload` is called. An answer to an earlier question is never shown for a later one.
 */
function useLoaded<T>(fetcher: Fetcher<T>): {
  loaded: Loaded<T>;
  reload: () => void;
} {
  const [answer, setAnswer] = useState<{
    asked: Fetcher<T>;
    loaded: Loaded<T>;
  } | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let current = true;
    const settle = (loaded: Loaded<T>) => {
      if (current) setAnswer({ asked: fetcher, loaded });
    };
    fetcher().then(
      ({ data, response }) => {
        if (data !== undefined) settle({ status: "ready", data });
        else settle({ status: response.status === 404 ? "missing" : "error" });
      },
      () => {
        settle({ status: "error" });
      },
    );
    return () => {
      current = false;
    };
  }, [fetcher, attempt]);

  return {
    loaded: answer?.asked === fetcher ? answer.loaded : { status: "loading" },
    reload: () => {
      setAnswer(null);
      setAttempt((count) => count + 1);
    },
  };
}

/** A Team's Runs, newest first (the API sorts them). */
export function useTeamRuns(team: string) {
  return useLoaded<Run[]>(
    useCallback(
      () => api.GET("/api/teams/{team}/runs", { params: { path: { team } } }),
      [team],
    ),
  );
}

/** One Run. */
export function useRun(run: string) {
  return useLoaded<Run>(
    useCallback(
      () => api.GET("/api/runs/{run}", { params: { path: { run } } }),
      [run],
    ),
  );
}

/** One Run's transcript, as the CLI would brief it. */
export function useTranscript(run: string) {
  return useLoaded<TranscriptEvent[]>(
    useCallback(
      () =>
        api.GET("/api/runs/{run}/transcript", { params: { path: { run } } }),
      [run],
    ),
  );
}
