// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** From the text that a user pastes to the table that the server reads: what the page proposes, and what the user says. */

import type { TableColumn } from "@/api/types";
import { t } from "@/language";
import { type Cells, figuresOf, isMissing, numberOf, type PublishedTable, readTable, wholeNumbers } from "./read-table";
import { figuresIn, isDetail, isRate, isTotal, sortLines, type SortedLines, type Versions, versionOf, versionsOf, yearIn } from "./table-lines";
import { A_COUNT, energyIn, guess, HOUSEHOLDS, type Inputs, isFigure, known, nameOf, numberNamed, type Role, wordsWithout } from "./written-population";

/** A text, and what the user says of it. What is not said is proposed. */
export interface Reading {
  text: string;
  year?: string;
  percent?: boolean;
  crossed?: boolean;
  /** For each column read: what it is, and the name that the user gives it. */
  roles: Record<number, Role>;
  names: Record<number, string>;
  /** What the incomes, and the numbers of households, are multiplied by. */
  times?: number;
  counted?: number;
  /** For each line of the text: whether it is read. */
  lines: Record<number, boolean>;
}

export const newReading = (text: string): Reading => ({ text, roles: {}, names: {}, lines: {} });

export interface TableProposed extends Pick<PublishedTable, "empty" | "loose"> {
  cells: Cells;
  /** The line of the text for each line of `cells`, without its headings. */
  lines: number[];
  roles: Role[];
  /** The columns that the table does not name: the user does. */
  toName: number[];
  /** Whether one that is read has no name yet. */
  lacksName: boolean;
  versions: Versions;
  /** The year read, among those of the table. */
  year: string | undefined;
  /** The year that the table is about, or that its title says. */
  about: number | undefined;
  crossed: boolean;
  canCross: boolean;
  times: number;
  counted: number;
  sorted: SortedLines;
  /** The figures have no heading. */
  noHeadings: boolean;
  /** How many households it counts, when the population has another number. */
  otherTotal: { counted: number; households: number } | null;
  /** Words that the other tables do not have for the same characteristic. */
  otherWords: { column: string; words: string[] }[];
}

const inPercents = /%|\bparts?\b|\bshares?\b/i;
const inThousands = /en milliers|in thousands|\((milliers|thousands|000s?)\b/i;
const inThousandEuros = /(milliers|thousands?)( d['’e]| of)? ?(euros?|€)|k ?€/i;

/** The parts that the headings share, such as "Households" in "Households, flat" and "Households, house". */
function sharedBy(headings: string[]): string[] {
  const [first = [], ...others] = headings.map((heading) => heading.split(", "));
  return first.filter((part) => others.length > 0 && others.every((other) => other.includes(part)));
}

export function propose(reading: Reading, inputs: Inputs, columns: TableColumn[], file?: string): TableProposed {
  const table = readTable(reading.text);
  const versions = versionsOf(table);
  const year = reading.year ?? versions.years.at(-1);
  const version = versionOf(table, year, reading.percent ?? false);
  const { headings } = version;

  // The columns of figures: one for each case, or one to choose
  const figures = figuresIn(version);
  const ofCases = figures.filter((i) => !isTotal(headings[i]) && !isDetail(headings[i]));
  const shared = sharedBy(ofCases.map((i) => headings[i]));
  const caseOf = (i: number) => headings[i].split(", ").filter((part) => !shared.includes(part) && part !== "%").join(", ");
  const canCross = ofCases.length > 1;
  const crossed = canCross && (reading.crossed ?? ofCases.every((i) => figuresOf(caseOf(i)) === null && !energyIn(headings[i], columns) && caseOf(i) !== ""));
  const chosen = Object.entries(reading.roles).find(([, role]) => isFigure(role))?.[0];
  const best = chosen === undefined ? bestOf(headings, figures, columns) : Number(chosen);
  const keys = headings.map((_, i) => i).filter((i) => !figures.includes(i));
  const place = crossed ? keys.length + 1 : best;

  // What the figures are: their heading says it, or else the title
  const heading = crossed ? shared.join(", ") : headings[best] ?? "";
  const said = energyIn(heading, columns) && figuresOf(heading) === null ? "mean" : figuresOf(heading);
  const isPercent = reading.percent ?? (said === "share" || (said !== "mean" && !/nombre|number|effectif|count/i.test(heading) && inPercents.test(table.around)));
  const kind = isPercent ? "share" : said ?? (figuresOf(table.around) === "mean" || /euros?\b|€/i.test(`${table.around} ${heading}`) ? "mean" : null);
  const role = reading.roles[place];
  const isMean = role?.startsWith("mean:") ?? kind === "mean";
  const isRated = role === "proportion" || (role === undefined && isRate(`${table.around} ${heading}`));
  const counting = isMean ? [] : crossed ? ofCases : best >= 0 ? [best] : [];
  const sorted = sortLines(version, counting, isPercent, !isRated, reading.lines);
  if (!sorted.wrongTotal && crossed && !isMean && !isRated) sorted.wrongTotal = wrongAcross(headings, sorted, ofCases, figures);

  const inLines = crossed
    ? [
      { line: 0, cells: [...keys.map((i) => headings[i]), "", heading || t.maker.table.figures] },
      ...sorted.read.flatMap(({ line, cells }) => ofCases.filter((i) => !isMissing(cells[i])).map((i) => ({ line, cells: [...keys.map((key) => cells[key]), caseOf(i), cells[i]] }))),
    ]
    : [{ line: 0, cells: headings }, ...sorted.read];
  const toName = inLines[0].cells.flatMap((name, i) => (name === "" ? [i] : []));
  const cells = inLines.map((one, i) => (i === 0 ? one.cells.map((name, column) => reading.names[column]?.trim() ?? name) : one.cells));

  const names = known(inputs).map((column): [string, string] => [nameOf(inputs.description, column, columns).toLowerCase(), column]);
  const roles = (cells.length > 1 ? guess(cells, place, kind, inputs, columns, file) : []).map((guessed, i): Role => {
    const one = reading.roles[i] ?? guessed;
    // Called as a characteristic that is known: it is this one
    const same = one === "new" ? names.find(([words]) => words === cells[0][i].toLowerCase())?.[1] : undefined;
    return same ? `is:${same}` : one;
  });

  const amounts = roles.flatMap((one, i) => (/^(limits|from|to):/.test(one) ? [`${headings[i]} ${table.around}`] : [])).join(" ");
  const times = amounts === "" ? 1 : inThousandEuros.test(amounts) ? 1000 : /par mois|mensuel|monthly|a month/i.test(amounts) ? 12 : 1;
  const households = `${heading} ${table.around}`.replace(inThousandEuros, "");
  const counted = reading.counted ?? (isPercent ? 1 : /en millions|in millions/i.test(households) ? 1_000_000 : inThousands.test(households) ? 1000 : 1);
  const total = roles[place] === "count" ? cells.slice(1).reduce((sum, row) => sum + (numberOf(row[place]) ?? 0) * counted, 0) : 0;
  const there = numberNamed(inputs.description, inputs.description.start.households ?? HOUSEHOLDS)?.value;
  const otherWords = roles.flatMap((one, i) => {
    const column = one.startsWith("is:") ? one.slice(3) : "";
    const words = column ? wordsWithout(inputs, column, file) : [];
    const others = [...new Set(cells.slice(1).map((row) => row[i]))].filter((word) => !words.includes(word.toLowerCase()));
    return words.length > 0 && others.length > 0 && wholeNumbers(others) === null ? [{ column: nameOf(inputs.description, column, columns), words: others }] : [];
  });
  return {
    cells, lines: inLines.slice(1).map(({ line }) => line), roles, toName, versions, year, crossed, canCross, counted, sorted, otherWords,
    empty: table.empty, loose: table.loose, times: reading.times ?? times,
    about: Number(year ?? versions.only ?? yearIn(table.around)) || undefined,
    lacksName: roles.some((one, i) => ["new", "limits:", "mean:"].includes(one) && cells[0][i] === ""),
    noHeadings: headings.length > 1 && headings.every((one) => one === ""),
    otherTotal: total > A_COUNT && there && Math.abs(total / there - 1) > 0.02 ? { counted: total, households: there } : null,
  };
}

/** The column of figures that a population needs: the mean of an energy, how many households, then their share. */
function bestOf(headings: string[], figures: number[], columns: TableColumn[]): number {
  const rank = (i: number): number => {
    const kind = figuresOf(headings[i]);
    if (energyIn(headings[i], columns) && kind !== "share") return 5;
    if (/population|personnes|persons|people|habitants/i.test(headings[i])) return 0;
    return kind === "count" ? 4 : kind === null ? 3 : kind === "share" ? 2 : 1;
  };
  const most = Math.max(...figures.map(rank));
  return figures.filter((i) => rank(i) === most).at(-1) ?? -1;
}

/** The first line whose cases do not add up to its own total, in the column "Total". */
function wrongAcross(headings: string[], { read }: SortedLines, cases: number[], figures: number[]): SortedLines["wrongTotal"] {
  const total = figures.find((i) => isTotal(headings[i]));
  if (total === undefined) return null;
  for (const { line, cells } of read) {
    const [said, sum] = [numberOf(cells[total]), Number(cases.reduce((all, i) => all + (numberOf(cells[i]) ?? 0), 0).toPrecision(12))];
    if (said !== null && Math.abs(said - sum) > Math.max(0.1 * cases.length, Number.isInteger(said) ? cases.length : 0)) return { line, words: cells[0], said, sum };
  }
  return null;
}
