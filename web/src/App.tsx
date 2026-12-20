import { Link, Outlet, Route, Routes, useOutletContext } from "react-router";
import { useMe, type Person } from "./api/me";
import { SignedOutScreen, UnreachableScreen } from "./components/signed-out";
import { Gallery } from "./gallery/Gallery";
import { WorkspaceSettings } from "./WorkspaceSettings";

function reload() {
  globalThis.location.reload();
}

/** Every screen behind sign-in: ask who is signed in once, and show what came back. */
function SignedIn() {
  const me = useMe();
  const address = globalThis.location.host;

  switch (me.status) {
    case "loading":
      return (
        <p role="status" className="p-4 text-muted-foreground md:p-8">
          Loading
        </p>
      );
    case "signed-in":
      return <Outlet context={me.person} />;
    case "signed-out":
      return <SignedOutScreen address={address} onSignIn={reload} />;
    case "unreachable":
      return <UnreachableScreen address={address} onRetry={reload} />;
  }
}

function Home() {
  const person = useOutletContext<Person>();
  return (
    <main className="flex flex-col gap-2 p-4 md:p-8">
      <h1 className="text-xl font-semibold">Pooka</h1>
      <p className="text-muted-foreground">Signed in as {person.subject}</p>
      <Link
        to="/settings"
        className="inline-flex min-h-11 items-center underline"
      >
        Workspace settings
      </Link>
    </main>
  );
}

function NotFound() {
  return (
    <main className="flex flex-col gap-2 p-4 md:p-8">
      <h1 className="text-xl font-semibold">Not found</h1>
      <p className="text-muted-foreground">There is nothing at this address.</p>
    </main>
  );
}

/** The app: every route, one signed-in check. */
export function App() {
  return (
    <Routes>
      <Route element={<SignedIn />}>
        <Route path="/" element={<Home />} />
        <Route path="/settings" element={<WorkspaceSettings />} />
        <Route path="/gallery" element={<Gallery />} />
      </Route>
      <Route path="*" element={<NotFound />} />
    </Routes>
  );
}
