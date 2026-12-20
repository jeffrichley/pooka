import { Route, Routes } from "react-router";
import { useMe } from "./api/me";

function Home() {
  const me = useMe();

  switch (me.status) {
    case "loading":
      return <p>Loading</p>;
    case "signed-in":
      return (
        <main>
          <h1>Pooka</h1>
          <p>Signed in as {me.person.subject}</p>
        </main>
      );
    case "signed-out":
      return (
        <main>
          <h1>Signed out</h1>
          <p>
            Pooka doesn&apos;t know who you are. Open it through your tailnet.
          </p>
        </main>
      );
    case "unreachable":
      return (
        <main>
          <h1>Can&apos;t reach Pooka</h1>
          <p>The server didn&apos;t answer. Try again in a moment.</p>
        </main>
      );
  }
}

function NotFound() {
  return (
    <main>
      <h1>Not found</h1>
      <p>There is nothing at this address.</p>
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
