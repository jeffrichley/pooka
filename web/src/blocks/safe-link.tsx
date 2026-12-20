import type { ReactNode } from "react";
import { webAddress } from "@/lib/web-address";

/**
 * A link from untrusted content. It shows the address's real domain beside the label, so a
 * label can't pass itself off as somewhere else, and opens in a new tab with `noopener
 * noreferrer`. An address that isn't `http:` or `https:` isn't a link: the label shows
 * as plain text.
 */
export function SafeLink({
  href,
  children,
}: {
  href: string | undefined;
  children: ReactNode;
}) {
  const url = webAddress(href ?? "");
  if (url === null) return <span>{children}</span>;
  return (
    <>
      <a
        href={url.href}
        target="_blank"
        rel="noopener noreferrer"
        className="text-primary underline"
      >
        {children}
      </a>{" "}
      <span className="text-xs break-all text-muted-foreground">
        ({url.hostname})
      </span>
    </>
  );
}
