import createClient from "openapi-fetch";
import type { paths } from "./schema";

/**
 * The API client, typed from the server's OpenAPI (`schema.ts`, generated). The app
 * and the API share one origin, so the base is the page's own.
 */
export const api = createClient<paths>({
  baseUrl: globalThis.location.origin,
  // Look `fetch` up per call: the client would otherwise keep the one it saw at import,
  // before a test's network layer has wrapped it.
  fetch: (request) => globalThis.fetch(request),
});
