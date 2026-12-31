// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** From the text that a user pastes to the table that the server reads: what the page proposes, and what the user says. */

import type { TableColumn } from "@/api/types";
import { t } from "@/language";
import { type Cells, figuresOf, numberOf, readTable } from "./read-table";
import { holdsFigures, isDetail, isTotal, sortLines, type SortedLines, type Versions, versionOf, versionsOf } from "./table-lines";
import { A_COUNT, energyIn, guess, HOUSEHOLDS, type Inputs, nameOf, known, numberNamed, type Role } from "./written-population";

/** A text, and what the user says of it. What is not said is proposed. */
export interface Reading {
  text: string;
  year?: string;
  percent?: boolean;
  crossed?: boolean;
  /** What the columns of a crossed table are, such as the type of home. */
  cases?: string;
  /** For each column read: what it is, and its name. */
  roles: Record<number, Role>;
  names: Record<number, string>;
  /** What the incomes and the numbers of households are multiplied by. */
  times?: number;
  counted?: number;
  /** For each line of the text: whether it is read. */
  lines: Record<number, boolean>;
}

export const newReading = (text: string): Reading => ({ text, roles: {}, names: {}, lines: {} });

export interface TableProposed {
  cells: Cells;
  /** The line of the text for each line of `cells`, without its headings. */
  lines: number[];
  roles: Role[];
  /** The columns without a name. */
  unnamed: number[];
  versions: Versions;
  year: string | undefined;
  crossed: boolean;
  canCross: boolean;
  times: number;
  counted: number;
  sorted: SortedLines;
  empty: { line: number; words: string }[];
  loose: string[];
  /** The figures have no heading. */
  noHeadings: boolean;
  /** How many households it counts, when the population has another number. */
  otherTotal: { counted: number; households: number } | null;
}

const isFigure = (role: Role) => ["count", "share", "proportion"].includes(role) || role.startsWith("mean:");
const inThousands = (words: string): boolean => /en milliers|in thousands|\(milliers|\(thousands|\(000s?\)/i.test(words);
const inEuros = /(milliers|thousands?)( d['’e]| of)? ?(euros?|€)|k ?€/i;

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
  const figures = headings.map((_, i) => i).filter((i) => i > 0 && holdsFigures(version, i));
  const ofCases = figures.filter((i) => !isTotal(headings[i]) && !isDetail(headings[i]));
  const shared = sharedBy(ofCases.map((i) => headings[i]));
  const caseOf = (i: number) => headings[i].split(", ").filter((part) => !shared.includes(part) && part !== "%").join(", ");
  const canCross = ofCases.length > 1;
  const crossed = canCross && (reading.crossed ?? ofCases.every((i) => figuresOf(caseOf(i)) === null && !energyIn(headings[i], columns) && caseOf(i) !== ""));
  const said = crossed ? shared.join(", ") : "";
  const inTitle = `${table.around} ${said}`;

  const chosen = Object.entries(reading.roles).find(([, role]) => isFigure(role))?.[0];
  const best = crossed ? -1 : chosen !== undefined && !crossed ? Number(chosen) : bestOf(headings, figures, columns);
  const counting = crossed ? ofCases : best >= 0 ? [best] : [];
  const kind = figuresOf(crossed ? said : headings[best] ?? "") ?? (energyIn(headings[best] ?? "", columns) ? "mean" : null);
  const inPercent = kind === "share" || (kind === null && /%|\bparts?\b|\bshares?\b/i.test(inTitle)) || (reading.percent ?? false);
  const isMean = reading.roles[best]?.startsWith("mean:") ?? kind === "mean";
  const sorted = sortLines(version, isMean ? [] : counting, inPercent, reading.lines);
  if (!sorted.wrongTotal && crossed) sorted.wrongTotal = wrongAcross(version.headings, sorted, ofCases, figures);

  const keys = headings.map((_, i) => i).filter((i) => !figures.includes(i));
  const name = (i: number, heading: string) => reading.names[i] ?? heading;
  const inLines = crossed
    ? [
      { line: 0, cells: [...keys.map((i, place) => name(place, headings[i])), name(keys.length, reading.cases ?? ""), said || t.maker.table.figures] },
      ...sorted.read.flatMap(({ line, cells }) => ofCases.map((i) => ({ line, cells: [...keys.map((key) => cells[key]), caseOf(i), cells[i]] }))),
    ]
    : [{ line: 0, cells: headings.map((heading, i) => name(i, heading)) }, ...sorted.read];
  const cells = inLines.map((one) => one.cells);
  const place = crossed ? keys.length + 1 : best;

  const guessed = cells.length > 1 ? guess(cells, place, inPercent, inputs, columns, file) : [];
  const names = known(inputs).map((column): [string, string] => [nameOf(inputs.description, column, columns).toLowerCase(), column]);
  const roles = guessed.map((role, i): Role => {
    const one = reading.roles[i] ?? role;
    // Named as a characteristic that is known: it is this one
    const same = one === "new" ? names.find(([words]) => words === cells[0][i].toLowerCase())?.[1] : undefined;
    return same ? `is:${same}` : one;
  });

  const euros = roles.flatMap((role, i) => (/^(limits|from|to):/.test(role) ? [`${headings[i]} ${table.around}`] : [])).join(" ");
  const times = reading.times ?? (inEuros.test(euros) || (euros !== "" && inThousands(headings[0])) ? 1000 : /par mois|mensuel|monthly|a month/i.test(euros) ? 12 : 1);
  const households = `${crossed ? said : headings[best] ?? ""} ${table.around}`.replace(inEuros, "");
  const counted = reading.counted ?? (/en millions|in millions/i.test(households) ? 1_000_000 : inThousands(households) ? 1000 : 1);

  const total = roles[place] === "count" ? cells.slice(1).reduce((sum, row) => sum + (numberOf(row[place]) ?? 0) * counted, 0) : 0;
  const there = numberNamed(inputs.description, inputs.description.start.households ?? HOUSEHOLDS)?.value;
  return {
    cells, lines: inLines.slice(1).map(({ line }) => line), roles, versions, year, crossed, canCross, times, counted, sorted, empty: table.empty, loose: table.loose,
    unnamed: roles.flatMap((role, i) => (["new", "limits:", "mean:"].includes(role) && cells[0][i] === "" ? [i] : [])),
    noHeadings: headings.length > 1 && headings.every((heading) => heading === ""),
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
