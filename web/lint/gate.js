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

// esquery reads the pattern between slashes, so a slash inside it must be escaped.
const selectorPattern = colourLiteralPattern.replaceAll("/", String.raw`\/`);

/** ESLint's `no-restricted-syntax` entries for a colour literal in a string or template. */
export const colourLiteralSelectors = [
  { selector: `Literal[value=/${selectorPattern}/]`, message },
  { selector: `TemplateElement[value.raw=/${selectorPattern}/]`, message },
];

/**
 * The gate's rules for `.ts` and `.tsx`, in ESLint flat-config form.
 * @type {import("eslint").Linter.Config[]}
 */
export const gateConfig = [
  {
    files: ["**/*.{ts,tsx}"],
    languageOptions: { parser: tseslint.parser },
    plugins: { "better-tailwindcss": betterTailwindcss },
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
      "no-restricted-syntax": ["error", ...colourLiteralSelectors],
    },
  },
];
