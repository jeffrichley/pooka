import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { colourLiteralPattern } from "./gate.js";

const tokensFile = "tokens.css";

/**
 * The colour literals in a CSS text. Comments are skipped.
 * @param {string} css
 * @returns {{ line: number; text: string }[]}
 */
export function findColourLiterals(css) {
  /** @type {{ line: number; text: string }[]} */
  const found = [];
  const pattern = new RegExp(colourLiteralPattern, "g");
  // Blank out comments but keep their newlines, so line numbers stay right.
  const code = css.replace(/\/\*[\s\S]*?\*\//g, (comment) =>
    comment.replace(/[^\n]/g, " "),
  );
  code.split("\n").forEach((text, index) => {
    for (const match of text.matchAll(pattern)) {
      found.push({ line: index + 1, text: match[0].trim() });
    }
  });
  return found;
}

/**
 * Every `.css` file under a folder, except the tokens file.
 * @param {string} folder
 * @returns {string[]}
 */
export function cssFilesToCheck(folder) {
  return readdirSync(folder, { recursive: true, withFileTypes: true })
    .filter((entry) => entry.isFile() && entry.name.endsWith(".css"))
    .filter((entry) => entry.name !== tokensFile || entry.parentPath !== folder)
    .map((entry) => path.join(entry.parentPath, entry.name));
}

/**
 * Check every `.css` file under a folder but the tokens file.
 * @param {string} folder
 * @returns {string[]} one message per colour literal
 */
export function checkCssFolder(folder) {
  return cssFilesToCheck(folder).flatMap((file) =>
    findColourLiterals(readFileSync(file, "utf8")).map(
      ({ line, text }) =>
        `${file}:${String(line)}: raw colour "${text}" (colours live only in ${tokensFile})`,
    ),
  );
}
