import { ChevronRight, LoaderCircle, X } from "lucide-react";
import { useId, type ReactNode } from "react";
import type { TranscriptEvent } from "@/api/runs";

/** A scrolling mono well that holds what a tool was given or gave back. */
function Well({ title, children }: { title: string; children: ReactNode }) {
  const id = useId();
  return (
    <div className="flex flex-col gap-1">
      <p id={id} className="text-xs font-medium text-muted-foreground">
        {title}
      </p>
      <pre
        role="region"
        aria-labelledby={id}
        tabIndex={0}
        className="overflow-x-auto rounded-md bg-muted p-3 font-mono text-xs"
      >
        {children}
      </pre>
    </div>
  );
}

/**
 * A tool call as one line that expands (DESIGN.md, Transcript tool call): the tool, what
 * it was given cut to one line, and a cross when it failed. Opened, it shows the input,
 * then the output or the error. `running` marks a call whose result has not come yet.
 */
export function ToolCall({
  event,
  running,
  open = false,
}: {
  event: TranscriptEvent;
  running: boolean;
  /** Start expanded (the gallery shows one open). The Person can still toggle it. */
  open?: boolean;
}) {
  const tool = event.tool ?? "Tool result";
  const waiting = event.result == null && running;

  return (
    <details
      open={open}
      className="group rounded-md border border-border bg-card"
    >
      <summary className="flex min-h-11 cursor-pointer items-center gap-2 px-3 no-marker md:pointer-fine:min-h-9">
        <ChevronRight
          aria-hidden="true"
          className="size-4 shrink-0 text-muted-foreground transition-transform group-open:rotate-90"
        />
        <span className="shrink-0 font-mono text-xs font-medium">{tool}</span>
        <span className="min-w-0 flex-1 truncate font-mono text-xs text-muted-foreground">
          {event.input}
        </span>
        {waiting && (
          <LoaderCircle
            role="img"
            aria-label="Running"
            className="size-4 shrink-0 animate-spin text-muted-foreground"
          />
        )}
        {event.is_error && (
          <X
            role="img"
            aria-label="Failed"
            className="size-4 shrink-0 text-destructive"
          />
        )}
      </summary>
      <div className="flex flex-col gap-3 border-t border-border p-3">
        {event.input != null && <Well title="Input">{event.input}</Well>}
        {event.result != null && (
          <Well title={event.is_error ? "Error" : "Output"}>
            {event.result}
          </Well>
        )}
        {event.result == null && (
          <p className="text-muted-foreground">
            {running ? "No output yet." : "No output was recorded."}
          </p>
        )}
      </div>
    </details>
  );
}
