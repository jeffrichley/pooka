import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { MemoryRouter } from "react-router";
import { expect, test } from "vitest";
import { App } from "./App";
import type { components } from "./api/schema";
import { server } from "./test/server";

type Person = components["schemas"]["Person"];

const person: Person = {
  id: "p1",
  workspace_id: "w1",
  subject: "jeff@example.test",
};

function openApp(path = "/") {
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

test("the app shows the signed-in Person", async () => {
  server.use(http.get("*/api/me", () => HttpResponse.json(person)));

  openApp();

  expect(await screen.findByText(/jeff@example\.test/)).toBeVisible();
});

test.each([401, 403])(
  "a %i from /api/me shows the signed-out screen",
  async (status) => {
    server.use(
      http.get("*/api/me", () =>
        HttpResponse.json({ detail: "no" }, { status }),
      ),
    );

    openApp();

    expect(
      await screen.findByRole("heading", { name: /signed out/i }),
    ).toBeVisible();
  },
);

test("the gallery is behind sign-in", async () => {
  server.use(
    http.get("*/api/me", () => HttpResponse.json({}, { status: 401 })),
  );

  openApp("/gallery");

  expect(
    await screen.findByRole("heading", { name: /signed out/i }),
  ).toBeVisible();
  expect(screen.queryByRole("heading", { name: "Gallery" })).toBeNull();
});

test("Workspace settings links to the gallery, which a signed-in Person opens", async () => {
  server.use(http.get("*/api/me", () => HttpResponse.json(person)));
  const user = userEvent.setup();

  openApp("/settings");
  await user.click(await screen.findByRole("link", { name: "Gallery" }));

  expect(await screen.findByRole("heading", { name: "Gallery" })).toBeVisible();
});

test("the home screen links to Workspace settings", async () => {
  server.use(http.get("*/api/me", () => HttpResponse.json(person)));
  const user = userEvent.setup();

  openApp();
  await user.click(
    await screen.findByRole("link", { name: "Workspace settings" }),
  );

  expect(
    await screen.findByRole("heading", { name: "Workspace settings" }),
  ).toBeVisible();
});

test("a server error shows that Pooka can't be reached, not signed out", async () => {
  server.use(
    http.get("*/api/me", () => new HttpResponse(null, { status: 500 })),
  );

  openApp();

  expect(
    await screen.findByRole("heading", { name: /can.t reach/i }),
  ).toBeVisible();
});

test("an unknown path shows not found without asking who is signed in", () => {
  openApp("/nowhere");

  expect(screen.getByRole("heading", { name: "Not found" })).toBeVisible();
});
