// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * What to read in a published table. It often holds several years, numbers next to their %, totals, and lines that
 * detail another one: each household must count once. What is left out is shown, and the user can change it.
 */

import { figuresOf, isMissing, type Line, numberOf, type PublishedTable, wholeNumbers } from "./read-table";

const TOTALS = /^(total|totaux|ensemble)\b|^(all|tous|toutes)( (the |les )?(households|homes|m[ée]nages|logements))?$/i;
const DETAIL = /^(dont|y compris|of which|including)\b/i;
const LIMITS = /^(from|to|de|à)$/i;
const YEARS = /^(ann[ée]e|year)s?$/i;
/** Two of them do not add up: "Rate of...", "Median wage". */
const RATE = /\b(taux|indices?|rates?|index|salaires?|wages?)\b|m[ée]dian|[ée]cart/i;
/** A year alone, or "in 2023". Not "from 2017 to 2023", nor "before 1919". */
const YEAR = /(?:^|\b(?:en|in) )((?:19|20)\d\d)(?!\d| ?(?:-|–|à|to|et|and|\/) ?\d)/i;

export const isTotal = (words: string): boolean => TOTALS.test(words);
export const isDetail = (words: string): boolean => DETAIL.test(words);
export const isRate = (words: string): boolean => RATE.test(words);
export const yearIn = (words: string): string | undefined => YEAR.exec(words)?.[1];
const under = ({ lines }: PublishedTable, place: number): string[] => lines.map(({ cells }) => cells[place]).filter(Boolean);

/** Whether a column holds figures, and not a characteristic such as 1, 2 or 3 persons. */
export function holdsFigures(table: PublishedTable, place: number): boolean {
  const [heading, cells] = [table.headings[place], under(table, place)];
  const numbers = cells.filter((cell) => numberOf(cell) !== null || isMissing(cell));
  if (cells.length === 0 || numbers.length < cells.length / 2 || LIMITS.test(heading) || YEARS.test(heading)) return false;
  const places = [...wholeNumbers([...new Set(cells)])?.values() ?? []].sort((one, other) => one - other);
  const isNumbering = places.length > 0 && places.every((one, i) => one === places[0] + i);
  return figuresOf(heading) !== null || YEAR.test(heading) || !isNumbering;
}

/** The columns of figures. When all of them look like numbers of persons, the last one holds the figures. */
export function figuresIn(table: PublishedTable & { hasYears?: boolean }): number[] {
  const places = table.headings.map((_, i) => i).slice(table.hasYears ? 0 : 1);
  const found = places.filter((i) => holdsFigures(table, i));
  const last = places.at(-1);
  return found.length > 0 || last === undefined || !under(table, last).some((cell) => numberOf(cell) !== null) ? found : [last];
}

// --- The parts --------------------------------------------------------------------------------------------

export interface Part { words: string; lines: Line[] }

/**
 * The parts of a table that is about one characteristic, then another one: "Type of home", its lines, "Tenure", its
 * lines. The heading of each part has no figure, or 100 in each column. None when the same words come back under each
 * one: these headings are cases, such as "Men" and "Women" above the same ages.
 */
export function partsOf({ lines, empty }: PublishedTable): Part[] {
  const isWhole = ({ cells }: Line) => !isTotal(cells[0]) && cells.slice(1).every((cell) => numberOf(cell) === 100);
  const headings = [...empty, ...lines.filter(isWhole).map(({ line, cells }) => ({ line, words: cells[0] }))].sort((one, other) => one.line - other.line);
  const parts = headings.map(({ line, words }, i) => ({ words, lines: lines.filter((one) => one.line > line && one.line < (headings[i + 1]?.line ?? Infinity)) }));
  const words = parts.flatMap((part) => part.lines.map(({ cells }) => cells[0]).filter((cell) => !isTotal(cell)));
  const totals = lines.filter(({ cells }) => isTotal(cells[0]));
  const isBefore = (line: Line) => line.line < headings[0].line && !totals.includes(line);
  if (parts.length < 2 || parts.some((part) => part.lines.length < 2) || new Set(words).size < words.length || lines.some(isBefore)) return [];
  // One total for all of them is that of each one
  return parts.map((part) => (totals.length === 1 && !part.lines.includes(totals[0]) ? { ...part, lines: [...part.lines, totals[0]] } : part));
}

// --- The years, and the numbers or their % ----------------------------------------------------------------

export interface Versions {
  /** From the first one. None when the table is about one year. */
  years: string[];
  /** The only year that its headings name. */
  only: string | undefined;
  /** Whether it gives numbers, and the % that they are. */
  both: boolean;
}

/** The year of each column. In "2012, %, 2017, %", each % is about the year before it. */
function yearsOf({ headings }: PublishedTable): (string | undefined)[] {
  const years: (string | undefined)[] = [];
  headings.forEach((heading, i) => {
    const own = heading.split(", ").map(yearIn).find(Boolean);
    const isTwice = headings.filter((other) => other === heading).length > 1;
    years.push(own ?? (isTwice ? years[i - 1] : undefined));
  });
  return years;
}

/** The columns in % that say the same as the numbers on their left. */
function percents(table: PublishedTable): number[] {
  const { headings } = table;
  const isShare = (i: number) => i > 0 && figuresOf(headings[i]) === "share" && !isDetail(headings[i]) && holdsFigures(table, i);
  const isNumber = (i: number) => i > 0 && holdsFigures(table, i) && !isRate(headings[i]) && !["share", "mean"].includes(figuresOf(headings[i]) ?? "");
  const found = headings.flatMap((_, i) => (isShare(i) && isNumber(i - 1) ? [i] : []));
  const years = yearsOf(table);
  return found.filter((i) => found.length > 1 || figuresOf(headings[i - 1]) === "count" || isTotal(headings[i - 1]) || years[i - 1]);
}

export function versionsOf(table: PublishedTable): Versions {
  const [columns, place] = [yearsOf(table).slice(1).filter((year) => year !== undefined), table.headings.findIndex((heading) => YEARS.test(heading))];
  const years = [...new Set(columns.length > 0 ? columns : place < 0 ? [] : under(table, place))].sort();
  return { years: years.length > 1 || place >= 0 ? years : [], only: years.length === 1 ? years[0] : undefined, both: percents(table).length > 0 };
}

/** The table for one year, with its numbers or its %. `percent` gives the % of each line, when the table says it. */
export function versionOf(table: PublishedTable, year: string | undefined, inPercent: boolean): PublishedTable & { percent: Map<number, number>; hasYears: boolean } {
  const { headings, lines } = table;
  const [years, twins, ofYears] = [yearsOf(table), percents(table), headings.findIndex((heading) => YEARS.test(heading))];
  const numbers = twins.map((i) => i - 1);
  const isRead = (i: number) => i !== ofYears && (year === undefined || years[i] === undefined || years[i] === year) && !(inPercent ? numbers : twins).includes(i);
  const read = headings.map((_, i) => i).filter(isRead);
  const twin = twins.filter((i) => isRead(inPercent ? i : i - 1));
  const ofYear = lines.filter(({ cells }) => ofYears < 0 || year === undefined || cells[ofYears] === year);
  return {
    ...table,
    hasYears: ofYears === 0, // the first column was that of the years: no other one is only words
    headings: read.map((i) => (inPercent && twins.includes(i) && /^\W*(en )?%\W*$/i.test(headings[i]) ? `${headings[i - 1]}, %` : headings[i])),
    lines: ofYear.map((line) => ({ ...line, cells: read.map((i) => line.cells[i]) })),
    percent: new Map(twin.length === 1 ? ofYear.flatMap(({ line, cells }) => { const share = numberOf(cells[twin[0]]); return share === null ? [] : [[line, share]]; }) : []),
  };
}

// --- The totals, and the lines counted twice --------------------------------------------------------------

/**
 * Why a line is not read: it adds all the others up, its details are read in its place, it details another one, its
 * figure is not published, or the user says so.
 */
export type Why = "total" | "whole" | "detail" | "missing" | "user";

export interface SortedLines {
  read: Line[];
  leftOut: { line: number; words: string; why: Why }[];
  /** A total that the lines read do not give. */
  wrongTotal: { line: number; words: string; said: number; sum: number } | null;
  /** What the lines read add up to, when they are % and do not make 100. */
  wrongWhole: number | null;
}

const sumOf = (numbers: number[]): number => Number(numbers.reduce((sum, one) => sum + one, 0).toPrecision(12));

/** What the last digit of these figures is worth: 0.1, 1, or 1000 when all of them are rounded to the thousand. */
function precisionOf(numbers: number[]): number {
  const decimals = Math.max(0, ...numbers.map((one) => String(one).split(".")[1]?.length ?? 0));
  if (decimals > 0) return 10 ** -decimals;
  return [1000, 100, 10].find((unit) => numbers.every((one) => one % unit === 0)) ?? 1;
}

/**
 * Leave out what would count a household twice.
 *
 * @param figures The columns that count households, or give their share. None for a mean.
 * @param inPercent Whether they are %.
 * @param addsUp False for rates: 12 % of men and 14 % of women do not make 26 %.
 * @param chosen What the user says of a line, by its number.
 */
export function sortLines(table: PublishedTable & { percent?: Map<number, number> }, figures: number[], inPercent: boolean, addsUp = true, chosen: Record<number, boolean> = {}): SortedLines {
  const { headings } = table;
  const isPublished = ({ cells }: Line) => figures.length === 0 || figures.some((i) => numberOf(cells[i]) !== null);
  const lines = table.lines.filter(isPublished);
  const keys = headings.map((_, i) => i).filter((i) => !figures.includes(i) && !holdsFigures(table, i));
  const numbers = lines.flatMap(({ cells }) => figures.map((i) => numberOf(cells[i]) ?? 0));
  const near = (one: number, other: number, count: number) => Math.abs(one - other) <= precisionOf(numbers) * figures.length * (count + 1) / 2 + 1e-9;
  const value = ({ cells }: Line) => sumOf(figures.map((i) => numberOf(cells[i]) ?? 0));
  const add = (some: Line[]) => sumOf(some.map(value));
  // The last line, or the first one, can add the others up without saying so: "Homes built before 2021"
  const ends = keys.length === 1 && figures.length > 0 && addsUp && lines.length > 3 && !lines.some(({ cells }) => isTotal(cells[keys[0]])) ? [lines[0], lines.at(-1)!] : [];
  const sums = ends.filter((line) => { const others = lines.filter((other) => other !== line && other.indent === line.indent); return value(line) > 0 && others.length > 2 && near(add(others), value(line), others.length); });
  const isSum = (line: Line) => sums.includes(line) || keys.some((i) => isTotal(line.cells[i]));
  const words = ({ cells }: Line) => keys.map((i) => cells[i]).filter(Boolean).join(", ");

  const parents = new Map<Line, Line>(); // each line that details another one
  const edge = Math.min(...lines.map(({ indent }) => indent));
  lines.forEach((line, i) => {
    const isInside = line.indent > edge;
    const parent = lines.slice(0, i).filter((other) => (isInside ? other.indent < line.indent : !DETAIL.test(words(other)))).at(-1);
    if (parent && (isInside || DETAIL.test(words(line)))) parents.set(line, parent);
  });
  const detailsOf = (parent: Line) => lines.filter((line) => parents.get(line) === parent);
  // Lines moved to the right say nothing when they are more than the line above them
  if (figures.length > 0 && addsUp) {
    for (const parent of new Set(parents.values())) {
      const details = detailsOf(parent);
      if (add(details) > value(parent) && !near(add(details), value(parent), details.length)) details.filter((line) => !DETAIL.test(words(line))).forEach((line) => parents.delete(line));
    }
  }
  const total = keys.length === 1 ? lines.find(isSum) : undefined;
  if (parents.size === 0 && keys.length === 1 && figures.length > 0 && addsUp) {
    // Nothing shows it, but a line is the sum of the next ones, and all of them are too many
    const all = lines.filter((line) => !isSum(line));
    const found = new Map<Line, Line>();
    for (let i = 0; i < all.length; i++) {
      const last = all.findIndex((_, j) => j > i + 1 && near(add(all.slice(i + 1, j + 1)), value(all[i]), j - i));
      if (last < 0 || value(all[i]) <= 0) continue;
      all.slice(i + 1, last + 1).forEach((line) => found.set(line, all[i]));
      i = last;
    }
    const left = all.filter((line) => !found.has(line));
    const isTooMuch = total ? !near(add(all), value(total), all.length) && near(add(left), value(total), left.length)
      : inPercent ? add(all) > 101 && add(left) <= 101 : precisionOf(numbers) === 1 && [...found.values()].every((line) => value(line) > 10_000);
    if (isTooMuch) found.forEach((parent, line) => parents.set(line, parent));
  }

  const whole = lines.filter((line) => !isSum(line) && !parents.has(line));
  // One line and its details: the details say more
  const ofTotals = (line: Line): boolean => { const parent = parents.get(line); return parent !== undefined && (isSum(parent) || ofTotals(parent)); };
  const kept = whole.length > 1 || parents.size === 0 ? whole : lines.filter((line) => !isSum(line) && !ofTotals(line) && detailsOf(line).length === 0);
  const read = table.lines.filter((line) => chosen[line.line] ?? kept.includes(line));
  const why = (line: Line): Why => (!lines.includes(line) ? "missing" : kept.includes(line) ? "user" : isSum(line) ? "total" : !parents.has(line) ? "whole" : "detail");
  const leftOut = table.lines.filter((line) => !read.includes(line)).map((line) => ({ line: line.line, words: words(line), why: why(line) }));

  const wrong = figures.length === 0 || !addsUp ? undefined : lines.filter((line) => isSum(line) && !read.includes(line)).flatMap((line) => {
    const same = read.filter(({ cells }) => keys.every((i) => isTotal(line.cells[i]) || ["", cells[i]].includes(line.cells[i])));
    const isNear = near(add(same), value(line), same.length) || Math.abs(add(same) - value(line)) < 0.001 * value(line);
    return same.length === 0 || value(line) === 0 || isNear ? [] : [{ line: line.line, words: words(line), said: value(line), sum: add(same) }];
  })[0];
  const shares = read.map((line) => table.percent?.get(line.line) ?? (inPercent ? value(line) : NaN));
  const sum = sumOf(shares);
  const share = sum > 0 && sum <= 1.02 ? 100 * sum : sum;
  return { read, leftOut, wrongTotal: wrong ?? null, wrongWhole: addsUp && keys.length === 1 && figures.length === 1 && !wrong && Math.abs(share - 100) > 1.5 ? share : null };
}
