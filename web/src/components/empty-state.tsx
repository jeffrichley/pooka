import { CircleAlert } from "lucide-react";
import { Button } from "@/components/ui/button";

/** Nothing here yet: a title and one sentence, no picture (DESIGN.md). */
export function EmptyState({
  title,
  description,
}: {
  title: string;
  description?: string;
}) {
  return (
    <div className="flex flex-col items-center gap-1 px-4 py-12 text-center">
      <p className="text-base font-semibold">{title}</p>
      {description !== undefined && (
        <p className="max-w-prose text-muted-foreground">{description}</p>
      )}
    </div>
  );
}

/** A skeleton in the shape of what is coming, announced as one status. */
export function LoadingState({ label }: { label: string }) {
  return (
    <div
      role="status"
      aria-label={label}
      className="flex flex-col gap-3 px-4 py-6"
    >
      <div className="h-4 w-1/3 animate-pulse rounded-sm bg-muted" />
      <div className="h-4 w-full animate-pulse rounded-sm bg-muted" />
      <div className="h-4 w-2/3 animate-pulse rounded-sm bg-muted" />
    </div>
  );
}

/** What failed, what to do, and a way to try again. */
export function ErrorState({
  title,
  description,
  onRetry,
}: {
  title: string;
  description: string;
  onRetry: () => void;
}) {
  return (
    <div className="flex flex-col items-center gap-3 px-4 py-12 text-center">
      <CircleAlert aria-hidden="true" className="size-6 text-destructive" />
      <div className="flex flex-col gap-1">
        <p className="text-base font-semibold">{title}</p>
        <p className="max-w-prose text-muted-foreground">{description}</p>
      </div>
      <Button onClick={onRetry}>Try again</Button>
    </div>
  );
}
