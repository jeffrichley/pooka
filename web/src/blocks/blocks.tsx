import type { components } from "@/api/schema";
import { KeyValueBlock } from "./key-value-block";
import { LinkBlock } from "./link-block";
import { MarkdownBlock } from "./markdown-block";
import { UnknownBlock } from "./unknown-block";

/** A Block of a kind this app knows. Generated from the server's schema. */
export type Block = components["schemas"]["Block"];

/** A Block of any kind, including one a newer server sent that this tab has never seen. */
export interface AnyBlock {
  id: string;
  type: string;
  [field: string]: unknown;
}

const knownKinds: ReadonlySet<string> = new Set<Block["type"]>([
  "markdown",
  "key_value",
  "link",
]);

function isKnown(block: AnyBlock): block is Block {
  return knownKinds.has(block.type);
}

/** One Block, drawn by its kind. A kind this app doesn't know gets a quiet card. */
export function BlockView({ block }: { block: AnyBlock }) {
  if (!isKnown(block)) return <UnknownBlock />;
  switch (block.type) {
    case "markdown":
      return <MarkdownBlock block={block} />;
    case "key_value":
      return <KeyValueBlock block={block} />;
    case "link":
      return <LinkBlock block={block} />;
  }
}

/** A list of Blocks, one under the next. */
export function Blocks({ blocks }: { blocks: readonly AnyBlock[] }) {
  return (
    <div className="flex flex-col gap-4">
      {blocks.map((block) => (
        <BlockView key={block.id} block={block} />
      ))}
    </div>
  );
}
