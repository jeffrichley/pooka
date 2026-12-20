import { useEffect, useState } from "react";
import { api } from "./client";
import type { components } from "./schema";

export type Person = components["schemas"]["Person"];

/** What `/api/me` has said so far. */
export type Me =
  | { status: "loading" }
  | { status: "signed-in"; person: Person }
  | { status: "signed-out" }
  | { status: "unreachable" };

/** Ask the server who is signed in. 401 and 403 both mean signed out. */
export function useMe(): Me {
  const [me, setMe] = useState<Me>({ status: "loading" });

  useEffect(() => {
    let current = true;
    api.GET("/api/me").then(
      ({ data, response }) => {
        if (!current) return;
        if (data !== undefined) setMe({ status: "signed-in", person: data });
        else if (response.status === 401 || response.status === 403)
          setMe({ status: "signed-out" });
        else setMe({ status: "unreachable" });
      },
      () => {
        if (current) setMe({ status: "unreachable" });
      },
    );
    return () => {
      current = false;
    };
  }, []);

  return me;
}
