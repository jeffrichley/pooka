import type { ReactElement } from "react";
import Markdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import type { components } from "@/api/schema";
import { webAddress } from "@/lib/web-address";
import { SafeLink } from "./safe-link";

type MarkdownBlockData = components["schemas"]["MarkdownBlock"];

// Untrusted text, drawn without ever fetching or running anything it names:
// - `skipHtml` drops raw HTML, so `<script>` and `<img>` never reach the page;
// - `img` renders nothing, so a markdown image can't make the browser fetch it;
// - `urlTransform` blanks any address that isn't http or https, and SafeLink then shows
//   such a link as plain text.
// Each element takes only its children: no attribute from the content reaches the page.
const elements: Components = {
  img: () => null,
  // A task-list box is a symbol with a name, not a form field.
  input: ({ checked }) => (
    <span role="img" aria-label={checked === true ? "Done" : "Not done"}>
      {checked === true ? "\u2611" : "\u2610"}
    </span>
  ),
  a: ({ href, children }) => <SafeLink href={href}>{children}</SafeLink>,
  h1: ({ children }) => <h3 className="text-lg font-semibold">{children}</h3>,
  h2: ({ children }) => <h4 className="text-base font-semibold">{children}</h4>,
  h3: ({ children }) => <h5 className="text-sm font-semibold">{children}</h5>,
  ul: ({ children }) => <ul className="list-disc pl-5">{children}</ul>,
  ol: ({ children }) => <ol className="list-decimal pl-5">{children}</ol>,
  blockquote: ({ children }) => (
    <blockquote className="border-l-2 border-border pl-3 text-muted-foreground">
      {children}
    </blockquote>
  ),
  code: ({ children }) => (
    <code className="rounded-sm bg-muted px-1 font-mono">{children}</code>
  ),
  pre: ({ children }) => (
    <pre tabIndex={0} className="overflow-x-auto rounded-md bg-muted p-3">
      {children}
    </pre>
  ),
  table: ({ children }) => (
    <div
      role="region"
      aria-label="Table"
      tabIndex={0}
      className="overflow-x-auto"
    >
      <table className="w-full text-left">{children}</table>
    </div>
  ),
  th: ({ children }) => (
    <th className="border-b border-border px-2 py-1">{children}</th>
  ),
  td: ({ children }) => (
    <td className="border-b border-border px-2 py-1">{children}</td>
  ),
};

function onlyWebAddresses(url: string): string {
  return webAddress(url)?.href ?? "";
}

/** GitHub-flavoured markdown with raw HTML and images dropped. */
export function MarkdownBlock({
  block,
}: {
  block: MarkdownBlockData;
}): ReactElement {
  if (block.text.trim() === "") {
    return <p className="text-muted-foreground">Nothing here.</p>;
  }
  return (
    <div className="flex flex-col gap-3 break-words">
      <Markdown
        remarkPlugins={[remarkGfm]}
        skipHtml
        urlTransform={onlyWebAddresses}
        components={elements}
      >
        {block.text}
      </Markdown>
    </div>
  );
}
