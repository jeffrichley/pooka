import { Link } from "react-router";

/**
 * Workspace settings, as small as it can be: the one place that links to the gallery.
 * Its sections arrive with the spec that builds settings.
 */
export function WorkspaceSettings() {
  return (
    <main className="flex flex-col gap-4 p-4 md:p-8">
      <h1 className="text-xl font-semibold">Workspace settings</h1>
      <ul className="flex flex-col gap-1">
        <li>
          <Link
            to="/gallery"
            className="inline-flex min-h-11 items-center underline"
          >
            Gallery
          </Link>
          <p className="text-muted-foreground">
            Every component in every state, at phone and laptop width.
          </p>
        </li>
      </ul>
    </main>
  );
}
