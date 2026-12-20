import type { components } from "@/api/schema";

type KeyValueBlockData = components["schemas"]["KeyValueBlock"];

/** A list of labelled facts: the key above the value on a phone, beside it on a laptop. */
export function KeyValueBlock({ block }: { block: KeyValueBlockData }) {
  if (block.items.length === 0) {
    return <p className="text-muted-foreground">Nothing here.</p>;
  }
  return (
    <dl className="flex flex-col divide-y divide-border">
      {block.items.map((item, index) => (
        <div
          key={`${String(index)}:${item.key}`}
          className="flex flex-col gap-0.5 py-2 first:pt-0 last:pb-0 md:flex-row md:gap-4"
        >
          <dt className="shrink-0 break-words text-muted-foreground md:w-48">
            {item.key}
          </dt>
          <dd className="min-w-0 break-words">{item.value}</dd>
        </div>
      ))}
    </dl>
  );
}
