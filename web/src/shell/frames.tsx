import { useState, type ReactNode } from "react";
import { EmptyState } from "@/components/empty-state";
import { cn } from "@/lib/utils";
import { inboxEmpty, type Copy } from "./copy";

type HeadingLevel = 1 | 2 | 3;

const headingTags = { 1: "h1", 2: "h2", 3: "h3" } as const;

/** A screen that has nothing on it yet: its title, and its empty state. */
export function ScreenFrame({
  title,
  empty,
  headingLevel = 1,
}: {
  title: string;
  empty: Copy;
  headingLevel?: HeadingLevel;
}) {
  const Title = headingTags[headingLevel];
  return (
    <div className="flex flex-col gap-4">
      <Title className="text-2xl font-semibold">{title}</Title>
      <div className="rounded-lg border border-border bg-card text-card-foreground">
        <EmptyState {...empty} />
      </div>
    </div>
  );
}

const filters = ["waiting", "all"] as const;
type InboxFilter = (typeof filters)[number];
const filterLabels: Record<InboxFilter, string> = {
  waiting: "Waiting",
  all: "All",
};

/** The inbox: what needs the Person, with a filter for just the Decisions waiting. */
export function InboxFrame({
  headingLevel = 1,
  initialFilter = "waiting",
}: {
  headingLevel?: HeadingLevel;
  initialFilter?: InboxFilter;
}) {
  const [filter, setFilter] = useState<InboxFilter>(initialFilter);
  const Title = headingTags[headingLevel];

  return (
    <div className="flex flex-col gap-4">
      <Title className="text-2xl font-semibold">Inbox</Title>
      <div role="group" aria-label="Filter the inbox" className="flex gap-2">
        {filters.map((option) => (
          <button
            key={option}
            type="button"
            aria-pressed={filter === option}
            onClick={() => {
              setFilter(option);
            }}
            className={cn(
              "inline-flex min-h-11 items-center rounded-full border border-border px-4 text-sm font-medium md:pointer-fine:min-h-9",
              filter === option
                ? "bg-foreground text-background"
                : "bg-card text-foreground hover:bg-muted",
            )}
          >
            {filterLabels[option]}
          </button>
        ))}
      </div>
      <div className="rounded-lg border border-border bg-card text-card-foreground">
        <EmptyState {...inboxEmpty[filter]} />
      </div>
    </div>
  );
}

/** Facts about one thing, as a list of labels and values. */
export function Facts({ items }: { items: readonly [string, ReactNode][] }) {
  return (
    <dl className="grid grid-cols-3 gap-x-4 gap-y-3 p-4">
      {items.map(([label, value]) => (
        <div key={label} className="contents">
          <dt className="text-muted-foreground">{label}</dt>
          <dd className="col-span-2 min-w-0 wrap-anywhere">{value}</dd>
        </div>
      ))}
    </dl>
  );
}
