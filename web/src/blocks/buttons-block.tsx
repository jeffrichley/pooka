import { LoaderCircle } from "lucide-react";
import type { components } from "@/api/schema";
import { Button } from "@/components/ui/button";

type ButtonsBlockData = components["schemas"]["ButtonsBlock"];

/** What a press reports: which Block, and which of its actions. */
export interface BlockAction {
  block_id: string;
  action: string;
}

export interface ButtonsState {
  /** Called with `{block_id, action}` when a button is pressed. */
  onAction?: ((event: BlockAction) => void) | undefined;
  /** Every button is off. */
  disabled?: boolean | undefined;
  /** The action being sent: that button spins and the rest are off. */
  pendingAction?: string | undefined;
}

/**
 * A row of buttons that stack to full width on a phone. A press tells the caller which
 * action was chosen and does nothing else: the caller decides what it means. While one is
 * pending, it spins and every other button is off.
 */
export function ButtonsBlock({
  block,
  onAction,
  disabled = false,
  pendingAction,
}: { block: ButtonsBlockData } & ButtonsState) {
  if (block.buttons.length === 0) {
    return <p className="text-muted-foreground">Nothing here.</p>;
  }
  const pending = pendingAction !== undefined;
  return (
    <div className="flex flex-col gap-2 md:flex-row md:flex-wrap">
      {block.buttons.map((button, index) => {
        const isPending = pending && button.action === pendingAction;
        return (
          <Button
            key={`${String(index)}:${button.action}`}
            variant={button.style}
            disabled={disabled || (pending && !isPending)}
            aria-busy={isPending || undefined}
            // A pending button keeps its colour, so it isn't `disabled`; it ignores presses.
            aria-disabled={isPending || undefined}
            onClick={() => {
              if (isPending) return;
              onAction?.({ block_id: block.id, action: button.action });
            }}
            className="h-auto w-full py-2 max-w-full text-center wrap-anywhere md:w-auto"
          >
            {isPending && (
              <LoaderCircle aria-hidden className="size-4 animate-spin" />
            )}
            {button.label}
          </Button>
        );
      })}
    </div>
  );
}
