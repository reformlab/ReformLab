// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * Read a published table, copied from a spreadsheet or saved as CSV: which cells are figures, limits such as
 * "10 000 à 20 000 €", or words. It only rewrites what the table says: the server checks it and makes the households.
 */

import { language } from "@/language";

/** The headings, then the lines. */
export type Cells = string[][];

const TOTALS = /^(total|ensemble)\b|^(all|tous|toutes)( (the |les )?(households|homes|m[ée]nages|logements))?$/i;
const NOTHING = /^(aucune?|sans|none|no|z[ée]ro)\b/i;
const plain = (cell: string): string => cell.replace(/[\s\u00a0\u202f]+/g, " ").trim();

function split(line: string, by: string): string[] {
  const cells = [""];
  let quoted = false;
  for (let i = 0; i < line.length; i++) {
    if (line[i] === '"' && quoted && line[i + 1] === '"') cells[cells.length - 1] += line[++i];
    else if (line[i] === '"') quoted = !quoted;
    else if (line[i] === by && !quoted) cells.push("");
    else cells[cells.length - 1] += line[i];
  }
  return cells.map(plain);
}

/** The cells of a text, without its titles, its notes, its totals and its empty columns. `leftOut` counts these lines. */
export function readCells(text: string): { cells: Cells; leftOut: number } {
  const lines = text.replace(/^\ufeff/, "").split(/\r?\n/).filter((line) => line.trim());
  const by = ["\t", ";", ","].find((sign) => lines.some((line) => line.includes(sign))) ?? ",";
  const rows = lines.map((line) => split(line, by));
  const width = Math.max(0, ...rows.map((row) => row.length));
  const full = rows.map((row) => [...row, ...Array<string>(width - row.length).fill("")]);
  // A title or a note fills one cell. In a table with "from" and "to", the first line has no lowest limit
  const table = width > 1 ? full.filter((row) => row.filter(Boolean).length > 1) : full;
  const [headings = [], ...body] = table;
  const [filled, ofTotals] = [headings.map((_, i) => table.some((row) => row[i])), headings.map((heading) => TOTALS.test(heading))];
  // A column of totals is left out, unless it holds the only figures
  const kept = filled.map((one, i) => one && !(ofTotals[i] && filled.filter((other, j) => other && !ofTotals[j]).length > 1));
  const cells = [headings, ...body.filter((row) => !row.some((cell) => TOTALS.test(cell)))].map((row) => row.filter((_, i) => kept[i]));
  return { cells, leftOut: lines.length - cells.length };
}

/** The headings of a table as the server reads it. */
export const headingsOf = (csv: string): string[] => split(csv.replace(/^\ufeff/, "").split(/\r?\n/, 1)[0], ",");

/** "1 234,5", "1,234.5" and "12 %". Null for words. "1,234" is above a thousand in English, and near one in French. */
export function numberOf(cell: string): number | null {
  let digits = plain(cell).replace(/^[€$£]\s*|\s*[€$£%]$/g, "").replace(/ /g, "");
  if (/^[1-9]\d{0,2}(,\d{3})+\.\d+$/.test(digits) || (language === "en" && /^[1-9]\d{0,2}(,\d{3})+$/.test(digits))) digits = digits.replaceAll(",", "");
  digits = digits.replace(",", ".");
  return /^[-−]?\d+(\.\d+)?$/.test(digits) ? Number(digits.replace("−", "-")) : null;
}

type Limits = [low: number | null, high: number | null];

/** "moins de 10 000 €", "10 to 19", "50 m² ou plus": the lowest and the highest number. Null for other words. */
export function limitsOf(cell: string): Limits | null {
  const text = plain(cell).toLowerCase();
  const times = /\d ?k ?€|\d ?k\b|milliers/.test(text) ? 1000 : 1;
  const found = [...text.replace(/m2/g, "m²").matchAll(/\d[\d ]*(?:[.,]\d+)*/g)]
    .map(([digits]) => times * Number(digits.trim().replace(/ /g, "").replace(/[.,](?=\d{3}\b)/g, "").replace(",", ".")));
  if (found.some(Number.isNaN)) return null;
  if (found.length === 2) return found[0] < found[1] ? [found[0], found[1]] : null;
  if (found.length !== 1) return null;
  if (/au moins|at least|or more|or over|and over|et plus|ou plus|plus de|over|above|more than|sup[ée]rieur|\+$|[>≥]/.test(text)) return [found[0], null];
  return /moins|under|below|less|up to|jusqu|au plus|at most|inf[ée]rieur|[<≤]/.test(text) ? [null, found[0]] : null;
}

/**
 * The limits of a column, when all its cells give some. "10 000 à 19 999" then "20 000 à 29 999" stops at 20 000: a
 * household with 19 999.5 is somewhere.
 */
export function columnLimits(cells: string[]): Map<string, Limits> | null {
  const read = new Map(cells.map((cell) => [cell, limitsOf(cell)]));
  if (cells.length === 0 || [...read.values()].includes(null)) return null;
  const limits = read as Map<string, Limits>;
  const starts = [...limits.values()].map(([low]) => low ?? 0);
  return new Map([...limits].map(([cell, [low, high]]) => [cell, [low, high === null ? null : starts.find((start) => start > high && start - high <= 1) ?? high]]));
}

/** 1, 2 and "3 or more" are numbers: the last one counts as 3. Null when a cell does not start with a whole number. */
export function wholeNumbers(cells: string[]): Map<string, number> | null {
  const read = new Map(cells.map((cell) => {
    const [, digits] = /^(\d{1,2})(?![\d.,]| \d)/.exec(cell) ?? [];
    return [cell, limitsOf(cell)?.every((one) => one !== null) ? NaN : digits ? Number(digits) : NOTHING.test(cell) ? 0 : NaN];
  }));
  const numbers = [...read.values()];
  return cells.length > 0 && !numbers.some(Number.isNaN) && new Set(numbers).size === read.size ? read : null;
}

/** What a heading says of the figures under it. */
export type Figures = "count" | "share" | "mean";
export function figuresOf(heading: string): Figures | null {
  if (/^(count|share|proportion|mean)$/i.test(heading)) return heading.toLowerCase().replace("proportion", "share") as Figures;
  if (/moyen|average|\bmean\b/i.test(heading)) return "mean";
  if (/%|\bparts?\b|share|percent|pourcent|proportion|fr[ée]quence/i.test(heading)) return "share";
  return /nombre|\bnb\b|effectif|number|count|m[ée]nages|households|logements/i.test(heading) ? "count" : null;
}

/** Whether each column after the first is a case, "flat" and "house", with its figures below. */
export const isCrossed = ([headings = [], ...rows]: Cells): boolean =>
  headings.length > 2 && headings.slice(1).every((heading, i) => (
    figuresOf(heading) === null && !/^(from|to|de|à)$/i.test(heading) && rows.length > 0 && rows.every((row) => numberOf(row[i + 1]) !== null || row[i + 1] === "")
  ));

/** The same figures with one line for each case. `name` says what the columns are. */
export const inLines = ([headings, ...rows]: Cells, name: string, figures: string): Cells => [
  [headings[0], name, figures],
  ...rows.flatMap((row) => headings.slice(1).map((heading, i) => [row[0], heading, row[i + 1]])),
];

const quoted = (cell: string): string => (/[",\n]/.test(cell) ? `"${cell.replaceAll('"', '""')}"` : cell);
export const writeCsv = (cells: Cells): string => `${cells.map((row) => row.map(quoted).join(",")).join("\n")}\n`;
