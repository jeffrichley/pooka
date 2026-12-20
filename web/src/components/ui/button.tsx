import { cva, type VariantProps } from "class-variance-authority";
import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

/**
 * The button (DESIGN.md, Components). Tap targets are 44px; a fine pointer on a wide
 * screen may drop to 36px. Disabled is a muted fill, never opacity.
 */
const buttonVariants = cva(
  "inline-flex min-h-11 items-center justify-center gap-2 rounded-md border border-transparent px-4 text-sm font-medium transition-colors disabled:border-border disabled:bg-muted disabled:text-muted-foreground md:pointer-fine:min-h-9",
  {
    variants: {
      variant: {
        primary: "bg-primary text-primary-foreground hover:bg-primary/90",
        destructive: "bg-destructive text-background hover:bg-destructive/90",
        secondary: "border-border bg-card text-foreground hover:bg-muted",
      },
    },
    defaultVariants: { variant: "secondary" },
  },
);

export type ButtonProps = ComponentProps<"button"> &
  VariantProps<typeof buttonVariants>;

export function Button({ className, variant, type, ...props }: ButtonProps) {
  return (
    <button
      type={type ?? "button"}
      className={cn(buttonVariants({ variant }), className)}
      {...props}
    />
  );
}
