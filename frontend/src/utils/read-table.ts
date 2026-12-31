// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * Read a published table, copied from a spreadsheet or saved as CSV: which cells are figures, limits such as
 * "10 000 à 20 000 €", or words. It only rewrites what the table says: the server checks it and makes the households.
 */

import { language } from "@/language";

/** The headings, then the lines. */
export type Cells = string[][];

/** A line of figures, with its number in the text, and how far its first word is from the edge. */
export interface Line { cells: string[]; line: number; indent: number }

/** A table as it is published. */
export interface PublishedTable {
  headings: string[];
  lines: Line[];
  /** Its title and its notes. */
  around: string;
  /** Lines with a word and no figure, in the middle of the others. */
  empty: { line: number; words: string }[];
  /** The text does not say above which columns these headings are: "2012, 2017, 2023". */
  loose: string[];
}

const NOTHING = /^(aucune?|sans|none|no|z[ée]ro)\b/i;
/** Without the sign of a note: "internet¹", "income [35]". "50 m²" stays. */
const plain = (cell: string): string => cell.replace(/[\s\u00a0\u202f]+/g, " ").trim().replace(/( ?\[\w{1,3}\])+$/, "").replace(/(?<!\bk?m)[¹²³⁰⁴-⁹]+$/, "");
const filled = ({ cells }: Line): number => cells.filter(Boolean).length;

/** The lines of a text. A cell between quotes can hold the separator, and a new line. */
function parse(text: string, by: string, withQuotes = true): Line[] {
  const lines: Line[] = [];
  let [cells, start, line, quoted] = [[""], 1, 1, false];
  const end = () => { lines.push({ cells: cells.map(plain), line: start, indent: /^[\s\u00a0]*/.exec(cells[0])![0].length }); };
  for (let i = 0; i < text.length; i++) {
    const last = cells.length - 1;
    if (quoted && text[i] === '"' && text[i + 1] === '"') cells[last] += text[++i];
    else if (text[i] === '"' && withQuotes && (quoted || cells[last] === "")) quoted = !quoted;
    else if (text[i] === "\n") {
      line++;
      if (quoted) cells[last] += " ";
      else {
        end();
        [cells, start] = [[""], line];
      }
    } else if (text[i] === by && !quoted) cells.push("");
    else cells[last] += text[i];
  }
  end();
  return quoted ? parse(text, by, false) : lines; // a quote that nothing closes is only a letter
}

const isYear = (cell: string): boolean => /^(19|20)\d\d ?(\([a-z]\)|\*+)?$/i.test(cell);

/** "nd", "///" or "…": the figure is not published. */
export const isMissing = (cell: string): boolean => /^(n\.?d\.?|n\.?a\.?|n\.?s\.?|[csx:–-]|\/{2,3}|\.{2,3}|…)$/i.test(cell);
const isFigureCell = (cell: string): boolean => numberOf(cell) !== null || isMissing(cell);

const IN_THOUSANDS = /^[€$£]?-?[1-9]\d{0,2}(,\d{3})+$/;
/** "3,941" is above a thousand in a table that writes "2.88": the screen can be in French, and the table in English. */
function withSpaces(rows: Line[]): Line[] {
  const cells = rows.flatMap((row) => row.cells);
  const hasDecimals = (mark: string) => cells.some((cell) => new RegExp(`^[€$£]?[\\d ]+\\${mark}\\d+ ?%?$`).test(cell) && !IN_THOUSANDS.test(cell));
  if (!cells.some((cell) => IN_THOUSANDS.test(cell)) || hasDecimals(",") || !(hasDecimals(".") || cells.some((cell) => /^[$£]\d/.test(cell)))) return rows;
  return rows.map((row) => ({ ...row, cells: row.cells.map((cell) => (IN_THOUSANDS.test(cell) ? cell.replaceAll(",", " ") : cell)) }));
}

/** Whether a line with numbers holds headings: years, or "1, 2, 3 or more". Not the figures of the first line. */
function hasNumbersForHeadings(rows: Line[], i: number): boolean {
  const { cells } = rows[i];
  const numbers = (row: string[]) => row.filter((cell) => numberOf(cell) !== null);
  const above = rows.slice(0, i).filter((row) => filled(row) > 1).at(-1);
  const next = rows.slice(i + 1).map((row) => row.cells.slice(1).filter(isFigureCell)).find((row) => row.length > 0);
  if (!next) return numbers(cells).every(isYear) && (!above || rows.length > i + 1); // its figures are not published
  if (numbers(cells).every(isYear)) {
    return !next.every(isYear) && (!above || ["", above.cells[0]].includes(cells[0]) || isYear(cells[0]) || cells.includes("%"));
  }
  const places = [...wholeNumbers(cells.slice(1))?.values() ?? []];
  return !above && places.length > 1 && places[0] <= 1 && places.every((place, k) => place === places[0] + k) && !next.every((cell) => /^1?\d$/.test(cell));
}

/** Each heading once above its columns: a table can write "2012" above "Number" and "%", on two lines. */
function headingsAbove(above: Line[], width: number): { headings: string[]; loose: string[] } {
  const loose: string[] = [];
  const last = above.at(-1);
  const rows = above.map((row): string[] => {
    const { cells } = row;
    // A spreadsheet leaves the other cells of a merged heading empty
    if (cells.length >= width) return row === last ? cells : cells.reduce<string[]>((all, cell, i) => [...all, cell || (i > 1 ? all[i - 1] : "")], []);
    const rest = Array<string>(width - cells.length).fill("");
    // A browser leaves out the first heading when it is empty
    if (row === last) return [...rest, ...cells];
    loose.push(cells.join(", "));
    return cells.length > last!.cells.length ? [...cells, ...rest] : [];
  });
  return { headings: Array.from({ length: width }, (_, i) => [...new Set(rows.map((row) => row[i]).filter(Boolean))].join(", ")), loose };
}

/** Read the text of a published table. Its totals are still there: see `sortLines`. */
export function readTable(text: string): PublishedTable {
  const clean = text.replace(/^\ufeff/, "").replace(/\r\n?/g, "\n");
  const by = ["\t", ";", ","].find((sign) => clean.includes(sign)) ?? ",";
  const rows = withSpaces(parse(clean, by).filter((row) => filled(row) > 0));
  const hasFigure = ({ cells }: Line) => cells.slice(1).some(isFigureCell);
  const found = rows.findIndex((row, i) => hasFigure(row) && !hasNumbersForHeadings(rows, i));
  // Without any figure, all of it is headings and words: the page says so
  const first = found >= 0 ? found : rows.reduce((last, row, i) => (filled(row) > 1 ? i + 1 : last), 0);
  // A title is alone on its line. Without other headings, the line just above the figures is one: "Share in %"
  const isTitle = (row: Line) => row.cells.slice(1).every((cell) => cell === "");
  const above = rows.slice(0, first).filter((row, i, all) => !isTitle(row) || (i === first - 1 && all.every(isTitle)));
  const width = Math.max(0, ...[...above, ...rows.slice(first)].map(({ cells }) => cells.length));
  const { headings, loose } = headingsAbove(above, width);

  const [lines, empty, around] = [[] as Line[], [] as PublishedTable["empty"], [] as string[]];
  const keysIn = ({ cells }: Line) => cells.findIndex(isFigureCell);
  rows.forEach((row, i) => {
    if (above.includes(row)) return;
    if (i < first || (width > 1 && filled(row) < 2)) {
      const words = row.cells.join("").trim();
      if (row.cells.length > 1 && i > rows.indexOf(above[0]) && rows.slice(i + 1).some(hasFigure)) empty.push({ line: row.line, words });
      else around.push(words);
      return;
    }
    // A cell merged over several lines is written on the first one only
    const before = lines.at(-1);
    const missing = width - row.cells.length;
    const isShort = before && missing > 0 && keysIn(before) - keysIn(row) === missing;
    const cells = isShort ? [...Array<string>(missing).fill(""), ...row.cells] : [...row.cells, ...Array<string>(missing).fill("")];
    const isWord = (place: number) => before !== undefined && place < keysIn(before) && headings[place]?.toLowerCase() !== "from";
    const start = cells.findIndex(Boolean); // after a word, an empty cell is about all: "All homes", then nothing
    lines.push({ ...row, cells: cells.map((cell, place) => (place < start && isWord(place) && keysIn({ ...row, cells }) > 1 ? before!.cells[place] : cell)) });
  });
  const used = headings.map((_, i) => lines.some(({ cells }) => cells[i]));
  const keep = (cells: string[]) => cells.filter((_, i) => used[i]);
  return { headings: keep(headings), lines: lines.map((line) => ({ ...line, cells: keep(line.cells) })), around: around.join("\n"), empty, loose };
}

/** The cells of a table that the page has written, or the server. */
export const readCsv = (csv: string): Cells => parse(csv.replace(/^\ufeff/, "").replace(/\r\n?/g, "\n"), ",").map(({ cells }) => cells).filter((cells) => cells.some(Boolean));

/** The headings of a table as the server reads it. */
export const headingsOf = (csv: string): string[] => readCsv(csv.split("\n", 1)[0])[0] ?? [];

/** "1 234,5", "1,234.5" and "12 %". Null for words. "1,234" is above a thousand in English, and near one in French. */
export function numberOf(cell: string): number | null {
  // "1 234 (p)" is a figure that may change
  let digits = plain(cell).replace(/ ?(\([a-z]\)|\*+)$/, "").replace(/^[€$£]\s*|\s*[€$£%]$/g, "").replace(/ /g, "").replace(/^[−–]/, "-");
  if (/^-?\d{1,3}(\.\d{3})+,\d+$/.test(digits)) digits = digits.replaceAll(".", ""); // 1.234,5 in German or in Spanish
  if (/^[1-9]\d{0,2}(,\d{3})+\.\d+$/.test(digits) || (language === "en" && /^[1-9]\d{0,2}(,\d{3})+$/.test(digits))) digits = digits.replaceAll(",", "");
  digits = digits.replace(",", ".");
  return /^-?\d+(\.\d+)?$/.test(digits) ? Number(digits) : null;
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

const quoted = (cell: string): string => (/[",\n]/.test(cell) ? `"${cell.replaceAll('"', '""')}"` : cell);
export const writeCsv = (cells: Cells): string => `${cells.map((row) => row.map(quoted).join(",")).join("\n")}\n`;

/** The text of a file, whatever saved it. A French Excel writes CSV in Windows-1252. Null when it is not text. */
export function textOfFile(content: ArrayBuffer): string | null {
  const [first, second] = new Uint8Array(content);
  const isWide = (first === 0xff && second === 0xfe) || (first === 0xfe && second === 0xff);
  const read = (encoding: string, fatal = false) => new TextDecoder(encoding, { fatal }).decode(content);
  let text: string;
  try {
    text = isWide ? read(first === 0xff ? "utf-16le" : "utf-16be") : read("utf-8", true);
  } catch {
    text = read("windows-1252");
  }
  return text.includes("\0") || text.startsWith("PK") ? null : text; // a workbook is a ZIP
}
