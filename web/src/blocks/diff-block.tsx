import { Minus, Plus } from "lucide-react";
import { useMemo } from "react";
import type { components } from "@/api/schema";
import { cn } from "@/lib/utils";
import { parseDiff, type DiffLine } from "./parse-diff";

type DiffBlockData = components["schemas"]["DiffBlock"];

const lineStyle: Record<DiffLine["kind"], string> = {
  add: "bg-success/10",
  remove: "bg-destructive/10",
  context: "",
  hunk: "bg-muted text-muted-foreground",
  note: "text-muted-foreground italic",
};

const signs: Record<DiffLine["kind"], string> = {
  add: "+",
  remove: "−",
  context: " ",
  hunk: " ",
  note: " ",
};

/**
 * A unified diff, drawn line by line: one line number, a sign beside it (colour never
 * works alone) and the text. A long or wide diff scrolls inside its own card.
 */
export function DiffBlock({ block }: { block: DiffBlockData }) {
  const diff = useMemo(() => parseDiff(block.patch), [block.patch]);

  return (
    <figure className="min-w-0 overflow-hidden rounded-md border border-border bg-card">
      <figcaption className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-border px-3 py-2">
        <span className="min-w-0 font-mono text-xs font-medium break-all">
          {block.path}
        </span>
        <span className="flex items-center gap-2 text-xs tabular-nums">
          <span className="inline-flex items-center gap-0.5 text-success">
            <Plus aria-hidden className="size-3" />
            <span>
              {diff.added}
              <span className="sr-only"> added</span>
            </span>
          </span>
          <span className="inline-flex items-center gap-0.5 text-destructive">
            <Minus aria-hidden className="size-3" />
            <span>
              {diff.removed}
              <span className="sr-only"> removed</span>
            </span>
          </span>
        </span>
      </figcaption>
      {diff.lines.length === 0 ? (
        <p className="px-3 py-4 text-muted-foreground">No changes.</p>
      ) : (
        <div
          role="region"
          aria-label={`Changes to ${block.path}`}
          tabIndex={0}
          className="max-h-96 overflow-auto"
        >
          <div className="w-max min-w-full font-mono text-xs">
            {diff.lines.map((line, index) => (
              <div
                key={index}
                data-kind={line.kind}
                className={cn("flex whitespace-pre", lineStyle[line.kind])}
              >
                <span
                  aria-hidden
                  className="w-12 shrink-0 px-2 text-right text-muted-foreground tabular-nums select-none"
                >
                  {line.number ?? ""}
                </span>
                <span aria-hidden className="w-4 shrink-0 select-none">
                  {signs[line.kind]}
                </span>
                <span className="pr-3">
                  {line.kind === "add" && (
                    <span className="sr-only">Added: </span>
                  )}
                  {line.kind === "remove" && (
                    <span className="sr-only">Removed: </span>
                  )}
                  {line.text}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </figure>
  );
}
