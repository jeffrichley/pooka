import type { components } from "@/api/schema";
import { ButtonsBlock, type ButtonsState } from "./buttons-block";
import { DiffBlock } from "./diff-block";
import { ImageBlock } from "./image-block";
import { KeyValueBlock } from "./key-value-block";
import { LinkBlock } from "./link-block";
import { MarkdownBlock } from "./markdown-block";
import { TableBlock } from "./table-block";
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
  "table",
  "diff",
  "link",
  "image",
  "buttons",
]);

function isKnown(block: AnyBlock): block is Block {
  return knownKinds.has(block.type);
}

/** One Block, drawn by its kind. A kind this app doesn't know gets a quiet card. Only buttons use `buttons`. */
export function BlockView({
  block,
  buttons,
}: {
  block: AnyBlock;
  buttons?: ButtonsState;
}) {
  if (!isKnown(block)) return <UnknownBlock />;
  switch (block.type) {
    case "markdown":
      return <MarkdownBlock block={block} />;
    case "key_value":
      return <KeyValueBlock block={block} />;
    case "table":
      return <TableBlock block={block} />;
    case "diff":
      return <DiffBlock block={block} />;
    case "link":
      return <LinkBlock block={block} />;
    case "image":
      return <ImageBlock block={block} />;
    case "buttons":
      return <ButtonsBlock block={block} {...buttons} />;
  }
}

/** A list of Blocks, one under the next. */
export function Blocks({
  blocks,
  buttons,
}: {
  blocks: readonly AnyBlock[];
  buttons?: ButtonsState;
}) {
  return (
    <div className="flex flex-col gap-4">
      {blocks.map((block) => (
        <BlockView key={block.id} block={block} {...(buttons && { buttons })} />
      ))}
    </div>
  );
}
