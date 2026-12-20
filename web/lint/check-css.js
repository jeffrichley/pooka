// Fails on a colour literal in any .css file under src/ except tokens.css.
import path from "node:path";
import process from "node:process";
import { checkCssFolder } from "./css-literals.js";

const problems = checkCssFolder(path.resolve(import.meta.dirname, "../src"));
for (const problem of problems) console.error(problem);
process.exit(problems.length === 0 ? 0 : 1);
