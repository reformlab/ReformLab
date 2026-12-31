// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Give a file to the browser, which saves it as a download. */
export function saveFile(content: Blob, name: string): void {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(content);
  link.download = name;
  link.click();
  URL.revokeObjectURL(link.href);
}

/** Save a table: the names of its columns, then a line for each row. */
export function saveCsv(lines: Record<string, unknown>[], name: string): void {
  saveFile(new Blob(["\ufeff", csvOf(lines)], { type: "text/csv" }), `${name}.csv`);
}

export function csvOf(lines: Record<string, unknown>[]): string {
  const names = [...new Set(lines.flatMap((line) => Object.keys(line)))];
  return [names, ...lines.map((line) => names.map((name) => line[name]))].map((cells) => cells.map(escapeCsvField).join(",")).join("\n");
}

/** Escape a CSV field: quote if it contains commas/quotes/newlines; prefix formula characters. */
export function escapeCsvField(val: unknown): string {
  if (typeof val === "number") return String(val); // -58 is a number, not a formula
  let s = String(val ?? "");
  // Prefix formula-injection characters to prevent spreadsheet formula execution
  if (s.length > 0 && "=+-@\t".includes(s[0])) {
    s = `'${s}`;
  }
  // Wrap in double-quotes if the value contains commas, quotes, or newlines
  if (s.includes(",") || s.includes('"') || s.includes("\n") || s.includes("\r")) {
    s = `"${s.replace(/"/g, '""')}"`;
  }
  return s;
}
