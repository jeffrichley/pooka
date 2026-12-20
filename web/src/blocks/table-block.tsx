import type { components } from "@/api/schema";
import { cn } from "@/lib/utils";

type TableBlockData = components["schemas"]["TableBlock"];

const number = /^[-+]?[$€£]?\d[\d,]*(\.\d+)?%?$/;

/** A column of figures lines up on the right; any text in it keeps it on the left. */
function numericColumns(block: TableBlockData): boolean[] {
  return block.columns.map((_, column) => {
    const cells = block.rows
      .map((row) => row[column])
      .filter((cell): cell is string => cell !== undefined && cell !== "");
    return cells.length > 0 && cells.every((cell) => number.test(cell.trim()));
  });
}

/**
 * A grid of text. A wide or long table scrolls inside its own card, with the header row
 * and the first column held in place, so the page never scrolls sideways.
 */
export function TableBlock({ block }: { block: TableBlockData }) {
  if (block.columns.length === 0 && block.rows.length === 0) {
    return <p className="text-muted-foreground">Nothing here.</p>;
  }
  const figures = numericColumns(block);
  const caption = block.caption ?? "";
  const columnCount = Math.max(
    block.columns.length,
    ...block.rows.map((row) => row.length),
  );
  const columns = Array.from({ length: columnCount }, (_, i) => i);

  return (
    <div
      role="region"
      aria-label={caption === "" ? "Table" : caption}
      tabIndex={0}
      className="max-h-96 min-w-0 overflow-auto rounded-md border border-border bg-card"
    >
      <table className="w-max min-w-full border-separate border-spacing-0 text-left">
        {caption !== "" && (
          <caption className="border-b border-border px-3 py-2 text-left text-xs font-medium text-muted-foreground">
            {caption}
          </caption>
        )}
        <thead>
          <tr>
            {columns.map((column) => (
              <th
                key={column}
                scope="col"
                className={cn(
                  "sticky top-0 border-b border-border bg-muted px-3 py-2 text-xs font-medium whitespace-nowrap",
                  column === 0 && "left-0 z-10",
                  figures[column] === true && "text-right",
                )}
              >
                {block.columns[column] ?? ""}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {block.rows.length === 0 ? (
            <tr>
              <td
                colSpan={columnCount}
                className="px-3 py-4 text-muted-foreground"
              >
                No rows.
              </td>
            </tr>
          ) : (
            block.rows.map((row, rowIndex) => (
              <tr key={rowIndex}>
                {columns.map((column) => (
                  <td
                    key={column}
                    className={cn(
                      "border-b border-border px-3 py-2 align-top",
                      column === 0 && "sticky left-0 bg-card font-medium",
                      figures[column] === true
                        ? "text-right tabular-nums"
                        : "min-w-32 break-words",
                    )}
                  >
                    {row[column] ?? ""}
                  </td>
                ))}
              </tr>
            ))
          )}
        </tbody>
      </table>
    </div>
  );
}
