import type { components } from "@/api/schema";
import { SafeLink } from "./safe-link";

type LinkBlockData = components["schemas"]["LinkBlock"];

/** A link: its label, then the address's real domain. */
export function LinkBlock({ block }: { block: LinkBlockData }) {
  return (
    <p className="break-words">
      <SafeLink href={block.url}>
        {block.label.trim() === "" ? block.url : block.label}
      </SafeLink>
    </p>
  );
}
