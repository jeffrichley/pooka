import { ImageOff } from "lucide-react";
import { useState } from "react";
import type { components } from "@/api/schema";

type ImageBlockData = components["schemas"]["ImageBlock"];

/**
 * Whether the app will ask the browser for this address: a Pooka asset path or an inline
 * `data:image/` URI, the server's rule (`ImageBlock` in `core/blocks.py`; keep the two in step) when it takes the Block. It is checked
 * again here because what is drawn may have been stored by an older server, and the page's
 * CSP would refuse anything else only after the request was tried.
 */
export function isPookaImage(src: string): boolean {
  if (/^data:image\//i.test(src)) return true;
  return (
    src.startsWith("/api/assets/") &&
    src.length > "/api/assets/".length &&
    !src.split("/").includes("..") &&
    !/[\\?#%]/.test(src)
  );
}

function Broken({ alt }: { alt: string }) {
  return (
    <div
      role="img"
      aria-label={`Image didn't load: ${alt}`}
      className="flex flex-col items-center gap-1 rounded-md border border-border bg-muted p-4 text-center text-muted-foreground"
    >
      <ImageOff aria-hidden className="size-5" />
      <p className="font-medium">Image didn't load</p>
      {alt !== "" && <p className="break-words">{alt}</p>}
    </div>
  );
}

/**
 * A picture from Pooka. It keeps its own proportions: the full width on a phone, 360px at
 * most on a laptop. One that can't load, or whose address isn't Pooka's, shows a muted
 * card with the alt text instead.
 */
export function ImageBlock({ block }: { block: ImageBlockData }) {
  const [failed, setFailed] = useState<string | null>(null);

  if (!isPookaImage(block.src) || failed === block.src) {
    return <Broken alt={block.alt} />;
  }
  return (
    <img
      src={block.src}
      alt={block.alt}
      {...(block.width != null && { width: block.width })}
      {...(block.height != null && { height: block.height })}
      onError={() => {
        setFailed(block.src);
      }}
      className="h-auto w-full rounded-md border border-border md:w-auto md:max-w-90"
    />
  );
}
