import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import {
  hostileBlock,
  hostileHost,
  keyValueFixtures,
  linkFixtures,
  markdownFixtures,
  unknownBlock,
} from "@/gallery/fixtures/blocks";
import { BlockView, Blocks, type AnyBlock } from "./blocks";

function draw(block: AnyBlock) {
  return render(<BlockView block={block} />);
}

test.each(markdownFixtures)(
  "a markdown Block draws its $state fixture",
  ({ block }) => {
    const { container } = draw(block);

    if (block.type === "markdown" && block.text === "") {
      expect(container).toHaveTextContent("Nothing here.");
    } else {
      expect(container).not.toBeEmptyDOMElement();
    }
  },
);

test("markdown is drawn as GitHub-flavoured markdown", () => {
  draw({
    id: "m",
    type: "markdown",
    text: "## Title\n\n- one\n- two\n\n~~gone~~\n\n| a | b |\n| - | - |\n| 1 | 2 |",
  });

  expect(screen.getByRole("heading", { name: "Title" })).toBeVisible();
  expect(screen.getAllByRole("listitem")).toHaveLength(2);
  expect(screen.getByRole("table")).toBeVisible();
  expect(screen.getByText("gone").tagName).toBe("DEL");
});

test("markdown drops raw HTML and images, and keeps the text around them", () => {
  const { container } = draw(hostileBlock);

  expect(container.querySelector("script")).toBeNull();
  expect(container.querySelector("img")).toBeNull();
  expect(container.innerHTML).not.toContain(hostileHost + "/pixel");
  expect(container.innerHTML).not.toContain(hostileHost + "/tracker");
  expect(container).toHaveTextContent("A normal paragraph before the trouble.");
});

test("a javascript: link in markdown shows as plain text, not a link", () => {
  draw(hostileBlock);

  expect(screen.getByText("Click for a prize")).toBeVisible();
  expect(screen.queryByRole("link", { name: "Click for a prize" })).toBeNull();
  expect(document.querySelector('[href^="javascript"]')).toBeNull();
});

test("a link in markdown shows its real domain and opens safely", () => {
  draw(hostileBlock);

  const link = screen.getByRole("link", { name: "A real link" });
  expect(link).toHaveAttribute("target", "_blank");
  expect(link).toHaveAttribute("rel", "noopener noreferrer");
  expect(screen.getByText(`(${hostileHost})`)).toBeVisible();
});

test("a key-value Block lists each key with its value", () => {
  const typical = keyValueFixtures[0]?.block;
  if (typical?.type !== "key_value") throw new Error("fixture");
  draw(typical);

  for (const item of typical.items) {
    expect(screen.getByText(item.key)).toBeVisible();
    expect(screen.getByText(item.value)).toBeVisible();
  }
  expect(screen.getAllByRole("term")).toHaveLength(typical.items.length);
});

test("an empty key-value Block says so", () => {
  draw({ id: "kv", type: "key_value", items: [] });

  expect(screen.getByText("Nothing here.")).toBeVisible();
});

test("a link Block shows the label and the address's real domain", () => {
  draw({
    id: "l",
    type: "link",
    label: "Docs",
    url: "https://docs.example.com/a/b?c=d",
  });

  const link = screen.getByRole("link", { name: "Docs" });
  expect(link).toHaveAttribute("href", "https://docs.example.com/a/b?c=d");
  expect(link).toHaveAttribute("target", "_blank");
  expect(link).toHaveAttribute("rel", "noopener noreferrer");
  expect(screen.getByText("(docs.example.com)")).toBeVisible();
});

test("a label can't hide the domain it really goes to", () => {
  draw({
    id: "l",
    type: "link",
    label: "https://your-bank.example",
    url: "https://phish.example.net/login",
  });

  expect(screen.getByText("(phish.example.net)")).toBeVisible();
});

test.each([
  "javascript:alert(1)",
  "JaVaScRiPt:alert(1)",
  "data:text/html,<b>x</b>",
  "/relative",
  "not a url",
])("a link Block with the address %s is plain text, not a link", (url) => {
  draw({ id: "l", type: "link", label: "Click me", url });

  expect(screen.getByText("Click me")).toBeVisible();
  expect(screen.queryByRole("link")).toBeNull();
});

test.each(linkFixtures)(
  "a link Block draws its $state fixture",
  ({ block }) => {
    draw(block);

    expect(screen.getByRole("link")).toBeVisible();
  },
);

test("a Block of a kind this app doesn't know shows a quiet card and nothing of it", () => {
  const { container } = draw({
    ...unknownBlock,
    secret: "do not show",
  });

  expect(container).toHaveTextContent("Can't show this here");
  expect(container).not.toHaveTextContent("do not show");
  expect(container).not.toHaveTextContent(unknownBlock.type);
});

test("a list of Blocks draws each Block, an unknown one among them", () => {
  render(
    <Blocks
      blocks={[
        { id: "a", type: "link", label: "Known", url: "https://example.com" },
        unknownBlock,
      ]}
    />,
  );

  expect(screen.getByRole("link", { name: "Known" })).toBeVisible();
  expect(screen.getByText("Can't show this here")).toBeVisible();
});
