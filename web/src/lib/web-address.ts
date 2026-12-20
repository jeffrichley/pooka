/**
 * The address behind a link from untrusted content, or `null` when it isn't one the app
 * will follow. Only `https:` and `http:` pass; `javascript:`, `data:` and a relative
 * address don't. The server checks the same rule when it takes a Block, and the client
 * checks again because what it draws may have been stored by an older server.
 */
export function webAddress(raw: string): URL | null {
  try {
    const url = new URL(raw);
    return url.protocol === "https:" || url.protocol === "http:" ? url : null;
  } catch {
    return null;
  }
}
