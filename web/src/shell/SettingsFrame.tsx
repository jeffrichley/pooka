import type { ReactNode } from "react";
import { Link } from "react-router";
import { EmptyState } from "@/components/empty-state";
import { cn } from "@/lib/utils";
import type { SettingsSection } from "./copy";

type HeadingLevel = 1 | 2 | 3;

const titleTags = { 1: "h1", 2: "h2", 3: "h3" } as const;
const sectionTags = { 1: "h2", 2: "h3", 3: "h4" } as const;

/** A link in the section list that leaves settings, such as the gallery. */
export interface SettingsLink {
  label: string;
  to: string;
  description: string;
}

const itemClass =
  "flex min-h-11 w-full flex-col justify-center rounded-md px-3 py-2 text-sm hover:bg-muted";

/**
 * A settings screen: a left-nav list of sections beside the chosen section. From 768px
 * both show. On a phone the list is its own screen, and a section opens over it.
 */
export function SettingsFrame({
  title,
  base,
  sections,
  links = [],
  selected,
  content = {},
  headingLevel = 1,
}: {
  title: string;
  /** The path the section ids hang from, such as `/settings`. */
  base: string;
  sections: readonly SettingsSection[];
  links?: readonly SettingsLink[];
  /** The open section's id. None: the list on a phone, the first section from 768px. */
  selected: string | undefined;
  /** What a section shows in place of its empty state, by id. */
  content?: Partial<Record<string, ReactNode>>;
  headingLevel?: HeadingLevel;
}) {
  const Title = titleTags[headingLevel];
  const SectionTitle = sectionTags[headingLevel];
  const listOnly = selected === undefined;
  const first = sections[0];
  const shown = sections.find((section) => section.id === selected) ?? first;

  return (
    <div className="flex flex-col gap-4">
      <Title
        className={cn("text-2xl font-semibold", !listOnly && "max-md:sr-only")}
      >
        {title}
      </Title>
      <div className="flex flex-col gap-6 md:flex-row md:gap-8">
        <nav
          aria-label={`${title} sections`}
          className={cn("md:w-56 md:shrink-0", !listOnly && "hidden md:block")}
        >
          <ul className="flex flex-col gap-1">
            {sections.map((section, index) => {
              const current = section.id === selected;
              const startsOpen = listOnly && index === 0;
              return (
                <li key={section.id}>
                  <Link
                    to={`${base}/${section.id}`}
                    aria-current={current ? "page" : undefined}
                    className={cn(
                      itemClass,
                      current && "bg-muted font-medium",
                      startsOpen && "md:bg-muted md:font-medium",
                    )}
                  >
                    {section.label}
                  </Link>
                </li>
              );
            })}
            {links.map((link) => (
              <li key={link.to}>
                <Link to={link.to} className={itemClass}>
                  {link.label}
                  <span className="text-xs font-normal text-muted-foreground">
                    {link.description}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </nav>
        {shown !== undefined && (
          <section
            aria-labelledby={`${base}-section`}
            className={cn(
              "flex min-w-0 flex-1 flex-col gap-4",
              listOnly && "hidden md:flex",
            )}
          >
            <Link
              to={base}
              className="inline-flex min-h-11 items-center underline md:hidden"
            >
              {title}
            </Link>
            <SectionTitle
              id={`${base}-section`}
              className="text-xl font-semibold"
            >
              {shown.label}
            </SectionTitle>
            <div className="rounded-lg border border-border bg-card text-card-foreground">
              {content[shown.id] ?? <EmptyState {...shown.empty} />}
            </div>
          </section>
        )}
      </div>
    </div>
  );
}
