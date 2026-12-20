import type { ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

type HeadingLevel = 1 | 2 | 3;
const headingTags = { 1: "h1", 2: "h2", 3: "h3" } as const;

function FullScreen({
  title,
  description,
  address,
  headingLevel = 1,
  className,
  children,
}: {
  title: string;
  description: string;
  address: string;
  headingLevel?: HeadingLevel;
  className?: string;
  children: ReactNode;
}) {
  const Heading = headingTags[headingLevel];
  return (
    <main
      className={cn(
        "mx-auto flex min-h-dvh max-w-sm flex-col items-center justify-center gap-6 p-4 text-center",
        className,
      )}
    >
      <p className="text-lg font-semibold">Pooka</p>
      <div className="flex flex-col gap-2">
        <Heading className="text-2xl font-semibold">{title}</Heading>
        <p className="text-muted-foreground">{description}</p>
      </div>
      {children}
      <p className="font-mono text-xs text-muted-foreground">{address}</p>
    </main>
  );
}

interface ScreenProps {
  /** The Workspace's address, shown so the Person knows which one this is. */
  address: string;
  headingLevel?: HeadingLevel;
  className?: string;
}

/** The whole-screen answer to a 401 or 403 from `/api/me`. */
export function SignedOutScreen({
  address,
  onSignIn,
  ...rest
}: ScreenProps & { onSignIn: () => void }) {
  return (
    <FullScreen
      title="You're signed out"
      description="Sign in to see your Teams and answer Decisions."
      address={address}
      {...rest}
    >
      <Button variant="primary" onClick={onSignIn}>
        Sign in
      </Button>
    </FullScreen>
  );
}

/** The same layout when the server didn't answer: nothing can be shown. */
export function UnreachableScreen({
  address,
  onRetry,
  ...rest
}: ScreenProps & { onRetry: () => void }) {
  return (
    <FullScreen
      title="Can't reach Pooka"
      description="The Workspace didn't answer. Check that it's running, then try again."
      address={address}
      {...rest}
    >
      <Button onClick={onRetry}>Try again</Button>
    </FullScreen>
  );
}
