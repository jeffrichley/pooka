import { asTeamHue, TeamChip } from "@/components/team-chip";
import { cn } from "@/lib/utils";
import { formatWhen } from "./format";

export interface NoticeData {
  id: string;
  /** Who sent it: Pooka, or a Team's Lead. */
  from: string;
  team?: { name: string; hue: number };
  title: string;
  message: string;
  /** When it was sent (ISO 8601). */
  sent_at: string;
}

/**
 * A message that needs no answer, so it has no buttons and is never orange. Unread has a
 * fill, an ink dot and a heavier title; read has none of them but keeps the dot's space,
 * so nothing shifts when it is read.
 */
export function NoticeCard({
  notice,
  read,
}: {
  notice: NoticeData;
  read: boolean;
}) {
  return (
    <article
      className={cn(
        "flex items-start gap-3 rounded-lg border border-border p-4",
        read ? "bg-background" : "bg-card text-card-foreground",
      )}
    >
      <span
        aria-hidden
        className={cn(
          "mt-2 size-2 shrink-0 rounded-full",
          !read && "bg-foreground",
        )}
      />
      <div className="flex min-w-0 flex-col gap-1">
        <h3
          className={cn(
            "text-base wrap-anywhere",
            read ? "font-normal" : "font-semibold",
          )}
        >
          {!read && <span className="sr-only">Unread: </span>}
          {notice.title}
        </h3>
        <p className="wrap-anywhere">{notice.message}</p>
        <p className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
          <span>{notice.from}</span>
          {notice.team !== undefined && (
            <TeamChip
              hue={asTeamHue(notice.team.hue)}
              name={notice.team.name}
            />
          )}
          <time dateTime={notice.sent_at}>{formatWhen(notice.sent_at)}</time>
        </p>
      </div>
    </article>
  );
}
