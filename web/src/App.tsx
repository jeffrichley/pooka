import { Route, Routes } from "react-router";
import { useMe } from "./api/me";

function Home() {
  const me = useMe();

  switch (me.status) {
    case "loading":
      return (
        <p role="status" className="p-4 text-muted-foreground md:p-8">
          Loading
        </p>
      );
    case "signed-in":
      return (
        <main className="flex flex-col gap-2 p-4 md:p-8">
          <h1 className="text-xl font-semibold">Pooka</h1>
          <p className="text-muted-foreground">
            Signed in as {me.person.subject}
          </p>
        </main>
      );
    case "signed-out":
      return (
        <main className="flex flex-col gap-2 p-4 md:p-8">
          <h1 className="text-xl font-semibold">Signed out</h1>
          <p className="text-muted-foreground">
            Pooka doesn&apos;t know who you are. Open it through your tailnet.
          </p>
        </main>
      );
    case "unreachable":
      return (
        <main className="flex flex-col gap-2 p-4 md:p-8">
          <h1 className="text-xl font-semibold">Can&apos;t reach Pooka</h1>
          <p className="text-muted-foreground">
            The server didn&apos;t answer. Try again in a moment.
          </p>
        </main>
      );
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
      <Route path="/" element={<Home />} />
      <Route path="*" element={<NotFound />} />
    </Routes>
  );
}
