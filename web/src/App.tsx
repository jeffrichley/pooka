import { Outlet, Route, Routes } from "react-router";
import { useMe } from "./api/me";
import { SignedOutScreen, UnreachableScreen } from "./components/signed-out";
import { Gallery } from "./gallery/Gallery";
import { TeamRun, TeamRuns } from "./runs/screens";
import { AppShell } from "./shell/AppShell";
import {
  Inbox,
  NewTeam,
  Secrets,
  TeamIndex,
  TeamScreen,
  TeamSettings,
  TeamViewFrame,
  WorkspaceSettings,
} from "./shell/screens";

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
        <Route element={<AppShell />}>
          <Route path="/" element={<Inbox />} />
          <Route path="/teams/:team" element={<TeamScreen />}>
            <Route index element={<TeamIndex />} />
            <Route path="page" element={<TeamViewFrame view="page" />} />
            <Route path="chat" element={<TeamViewFrame view="chat" />} />
            <Route path="lists" element={<TeamViewFrame view="lists" />} />
            <Route path="runs" element={<TeamRuns />} />
            <Route path="runs/:run" element={<TeamRun />} />
            <Route
              path="changelog"
              element={<TeamViewFrame view="changelog" />}
            />
            <Route path="settings/:section?" element={<TeamSettings />} />
          </Route>
          <Route path="/new-team" element={<NewTeam />} />
          <Route path="/secrets" element={<Secrets />} />
          <Route path="/settings/:section?" element={<WorkspaceSettings />} />
        </Route>
        <Route path="/gallery" element={<Gallery />} />
      </Route>
      <Route path="*" element={<NotFound />} />
    </Routes>
  );
}
