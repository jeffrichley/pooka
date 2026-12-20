// The rules that keep a raw value out of the app. `eslint.config.js` applies them to the
// source, and `gate.test.ts` runs them over bad fixtures so they can't be quietly loosened.
// The raw values themselves live only in src/tokens.css.
import path from "node:path";
import betterTailwindcss from "eslint-plugin-better-tailwindcss";
import tseslint from "typescript-eslint";

/** The CSS file Tailwind builds from: its `@theme` is what makes a class known. */
export const entryPoint = path.resolve(import.meta.dirname, "../src/index.css");

/** A Tailwind arbitrary value or property, such as `p-[13px]` or `text-[#333]`. */
export const arbitraryValuePattern = String.raw`\[([^\[\]]*?)\](?!:)`;

// Written as the source of a regex, so the same text feeds ESLint selectors and the CSS check.
const hex =
  "#([0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})(?![0-9a-zA-Z_-])";
const func = "(^|[^a-zA-Z0-9_-])(rgba?|hsla?|oklch|oklab|lab|lch|hwb|color)\\(";

/** Matches a colour literal: a hex colour, or a colour function such as `rgb(` or `oklch(`. */
export const colourLiteralPattern = `${hex}|${func}`;

const message =
  "Raw colour: use a semantic token class such as bg-card. Raw values live only in src/tokens.css.";

const hexColour = new RegExp(hex);
const colourFunction = new RegExp(func);

/** The class-name helpers whose string arguments are class names. */
const classHelpers = /^(cn|clsx|cva|twMerge)$/;
/** An object key that styles a colour, such as `color`, `backgroundColor` or `stroke`. */
const colourKey =
  /colou?r|background|border|outline|fill|stroke|shadow|caret|accent/i;

/**
 * Whether a node sits where a colour takes effect: a `className` or `style` prop, a class
 * helper's arguments, or an object key that styles a colour. Text such as "PR #123" elsewhere
 * is content, not colour, so a hex shape there is left alone.
 * @param {import("eslint").Rule.Node} node
 */
function inStylingContext(node) {
  for (let at = node.parent; at; at = at.parent) {
    if (at.type === "JSXAttribute") {
      // ESLint's node types leave JSX out, so name the shape read here.
      const attribute =
        /** @type {{ name: { type: string; name?: string } }} */ (
          /** @type {unknown} */ (at)
        );
      return /^(className|style)$/.test(attribute.name.name ?? "");
    }
    if (
      at.type === "CallExpression" &&
      at.callee.type === "Identifier" &&
      classHelpers.test(at.callee.name)
    ) {
      return true;
    }
    if (at.type === "Property" && !at.computed) {
      const key =
        at.key.type === "Identifier" ? at.key.name : String(at.key.value);
      if (colourKey.test(key)) return true;
    }
  }
  return false;
}

/**
 * Fails a colour literal in code: a colour function such as `rgb(` or `oklch(` anywhere, and
 * a hex colour where it styles something.
 * @type {import("eslint").Rule.RuleModule}
 */
const noColourLiteral = {
  meta: { type: "problem", schema: [] },
  create(context) {
    /** @param {import("eslint").Rule.Node} node @param {string} text */
    function check(node, text) {
      if (
        colourFunction.test(text) ||
        (hexColour.test(text) && inStylingContext(node))
      ) {
        context.report({ node, message });
      }
    }
    return {
      Literal(node) {
        if (typeof node.value === "string") check(node, node.value);
      },
      TemplateElement(node) {
        check(node, node.value.raw);
      },
    };
  },
};

/**
 * The gate's rules for `.ts` and `.tsx`, in ESLint flat-config form.
 * @type {import("eslint").Linter.Config[]}
 */
export const gateConfig = [
  {
    files: ["**/*.{ts,tsx}"],
    languageOptions: { parser: tseslint.parser },
    plugins: {
      "better-tailwindcss": betterTailwindcss,
      pooka: { rules: { "no-colour-literal": noColourLiteral } },
    },
    settings: { "better-tailwindcss": { entryPoint } },
    rules: {
      "better-tailwindcss/no-unknown-classes": "error",
      "better-tailwindcss/no-restricted-classes": [
        "error",
        {
          restrict: [
            {
              pattern: arbitraryValuePattern,
              message:
                "Arbitrary value: use a token or a Tailwind scale class, not a raw value.",
            },
          ],
        },
      ],
      "pooka/no-colour-literal": "error",
    },
  },
];
