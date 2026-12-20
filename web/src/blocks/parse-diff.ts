/** One drawn line of a diff. */
export interface DiffLine {
  kind: "add" | "remove" | "context" | "hunk" | "note";
  /** The line's number in the new file (or the old one, for a removal); none on a hunk header or note. */
  number: number | null;
  /** The line without its leading `+`, `-` or space. */
  text: string;
}

export interface ParsedDiff {
  lines: DiffLine[];
  added: number;
  removed: number;
}

const hunkHeader = /^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/;

/**
 * Read a unified diff. The file headers (`diff --git`, `index`, `---`, `+++`) before the
 * first hunk are dropped, because the Block's `path` already names the file. Inside a hunk
 * every line is a change, context or a `\ No newline` note, so a removed line that begins
 * with `--` is still a removal. A patch with no hunk header is read as one hunk from line 1.
 * Nothing here ever fails: untrusted text always parses to something drawable.
 */
export function parseDiff(patch: string): ParsedDiff {
  const lines: DiffLine[] = [];
  let added = 0;
  let removed = 0;
  let oldAt = 1;
  let newAt = 1;
  let inHunk = false;

  const raw = patch.split(/\r?\n/);
  if (raw.at(-1) === "") raw.pop();

  for (const line of raw) {
    const header = hunkHeader.exec(line);
    if (header) {
      inHunk = true;
      oldAt = Number(header[1]);
      newAt = Number(header[2]);
      lines.push({ kind: "hunk", number: null, text: line });
      continue;
    }
    if (
      !inHunk &&
      /^(diff |index |--- |\+\+\+ |new file|deleted file|similarity|rename |old mode|new mode)/.test(
        line,
      )
    ) {
      continue;
    }
    const sign = line.charAt(0);
    const text = line.slice(1);
    if (sign === "+") {
      added += 1;
      lines.push({ kind: "add", number: newAt, text });
      newAt += 1;
    } else if (sign === "-") {
      removed += 1;
      lines.push({ kind: "remove", number: oldAt, text });
      oldAt += 1;
    } else if (sign === "\\") {
      lines.push({ kind: "note", number: null, text: line.slice(2) });
    } else {
      lines.push({
        kind: "context",
        number: newAt,
        text: sign === " " ? text : line,
      });
      oldAt += 1;
      newAt += 1;
    }
  }
  return { lines, added, removed };
}
