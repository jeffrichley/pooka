// @vitest-environment node
// The gate's own rules (spec #56, "The gate's own rules"): each one must fail on a bad
// fixture, so a rule can't be quietly loosened. Here the class names and the literals are
// the point, so this is the one place a test checks them.
import { readFileSync } from "node:fs";
import path from "node:path";
import { ESLint } from "eslint";
import { describe, expect, test } from "vitest";
import { checkCssFolder, findColourLiterals } from "./css-literals.js";
import { gateConfig } from "./gate.js";

const fixtures = path.resolve(import.meta.dirname, "fixtures");
const src = path.resolve(import.meta.dirname, "../src");

async function ruleIdsFor(fixture: string) {
  const file = path.join(fixtures, fixture);
  const eslint = new ESLint({
    overrideConfigFile: true,
    overrideConfig: gateConfig,
    cwd: path.resolve(import.meta.dirname, ".."),
  });
  const [result] = await eslint.lintText(readFileSync(file, "utf8"), {
    filePath: file,
  });
  return (result?.messages ?? []).map((message) => message.ruleId);
}

describe("ESLint over .ts and .tsx", () => {
  test("a class Tailwind doesn't know fails no-unknown-classes", async () => {
    // The tokens remove Tailwind's palette, so a default-palette class is unknown.
    expect(await ruleIdsFor("unknown-class.tsx")).toContain(
      "better-tailwindcss/no-unknown-classes",
    );
  });

  test.each(["arbitrary-size.tsx", "arbitrary-colour.tsx"])(
    "an arbitrary value in %s fails no-restricted-classes",
    async (fixture) => {
      expect(await ruleIdsFor(fixture)).toContain(
        "better-tailwindcss/no-restricted-classes",
      );
    },
  );

  test("each kind of colour literal fails no-colour-literal", async () => {
    const ids = await ruleIdsFor("colour-literal.tsx");

    // A hex in a colour key, rgb(, hsl(, oklch(, a hex in a style prop, one in a template
    // and one in a class helper. The bare `accent` constant styles nothing, so it passes.
    expect(ids.filter((id) => id === "pooka/no-colour-literal")).toHaveLength(
      7,
    );
  });

  test("a hex shape in text, such as PR #123, passes", async () => {
    expect(await ruleIdsFor("hex-in-text.tsx")).toEqual([]);
  });

  test("tokens and semantic classes pass", async () => {
    expect(await ruleIdsFor("good.tsx")).toEqual([]);
  });
});

describe("the CSS check", () => {
  test("each kind of colour literal in a CSS file is found, comments aside", () => {
    const css = readFileSync(path.join(fixtures, "bad.css"), "utf8");

    // The fixture's four declarations (hex, rgb, hsl, oklch) fail; its comment doesn't.
    expect(findColourLiterals(css).map((hit) => hit.line)).toEqual([
      3, 4, 5, 6,
    ]);
  });

  test("a CSS file with only tokens passes", () => {
    const css = readFileSync(path.join(fixtures, "good.css"), "utf8");

    expect(findColourLiterals(css)).toEqual([]);
  });

  test("a folder with a bad CSS file fails", () => {
    expect(checkCssFolder(fixtures)).toHaveLength(4);
  });

  test("the app's CSS passes, because only tokens.css holds colours", () => {
    const tokens = readFileSync(path.join(src, "tokens.css"), "utf8");

    expect(findColourLiterals(tokens).length).toBeGreaterThan(0);
    expect(checkCssFolder(src)).toEqual([]);
  });
});
