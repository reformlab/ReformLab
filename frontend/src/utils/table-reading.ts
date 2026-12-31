// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** From the text that a user pastes to the table that the server reads: what the page proposes, and what the user says. */

import type { TableColumn } from "@/api/types";
import { t } from "@/language";
import { type Cells, figuresOf, isMissing, numberOf, type PublishedTable, readTable, wholeNumbers } from "./read-table";
import { figuresIn, isDetail, isRate, isTotal, type Part, partsOf, sortLines, type SortedLines, type Versions, versionOf, versionsOf, yearIn } from "./table-lines";
import { A_COUNT, energyIn, guess, HOUSEHOLDS, type Inputs, isFigure, known, nameOf, numberNamed, type Role, wordsWithout } from "./written-population";

/** A text, and what the user says of it. What is not said is proposed. */
export interface Reading {
  text: string;
  /** Which one, in a table made of several parts. */
  part?: number;
  year?: string;
  percent?: boolean;
  crossed?: boolean;
  /** Whether each % is the part of the households that are in one case, and the column of these %. */
  oneCase?: boolean;
  figure?: number;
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
  parts: Part[];
  versions: Versions;
  /** The year read, among those of the table. */
  year: string | undefined;
  /** The year that the table is about, or that its title says. */
  about: number | undefined;
  crossed: boolean;
  canCross: boolean;
  oneCase: boolean;
  canBeOneCase: boolean;
  /** The column of figures that is read, among those of the table. */
  figure: number;
  times: number;
  counted: number;
  sorted: SortedLines;
  /** The figures have no heading. */
  noHeadings: boolean;
  /** How many households it counts, when the population has another number. */
  otherTotal: { counted: number; households: number } | null;
  /** Numbers of households with decimals: a mean, or thousands. */
  notWhole: boolean;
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
  const whole = readTable(reading.text);
  const parts = partsOf(whole);
  const part = parts.at(reading.part ?? 0);
  const table = part ? { ...whole, headings: [part.words, ...whole.headings.slice(1)], lines: part.lines, empty: [] } : whole;
  const about = figuresOf(table.around.split("\n")[0]) ?? figuresOf(table.around);
  const versions = versionsOf(table);
  const year = reading.year ?? versions.years.at(-1);
  const version = versionOf(table, year, reading.percent ?? false);
  const { headings } = version;

  // The columns of figures: one for each case, or one to choose
  const figures = figuresIn(version);
  const ofCases = figures.filter((i) => !isTotal(headings[i]) && !isDetail(headings[i]));
  const shared = sharedBy(ofCases.map((i) => headings[i]));
  const caseOf = (i: number) => headings[i].split(", ").filter((part) => !shared.includes(part) && part !== "%").join(", ");
  // "Gas" is the mean of an energy, or one case of a table that counts homes by fuel
  const isEnergy = (i: number) => energyIn(headings[i] ?? "", columns) !== undefined && about !== "count" && about !== "share";
  const canCross = ofCases.length > 1;
  const crossed = canCross && (reading.crossed ?? ofCases.every((i) => figuresOf(caseOf(i)) === null && !isEnergy(i) && caseOf(i) !== ""));
  const chosen = Object.entries(reading.roles).find(([, role]) => isFigure(role))?.[0];
  const best = reading.figure ?? (chosen === undefined ? bestOf(version, figures, columns) : Number(chosen));
  const keys = headings.map((_, i) => i).filter((i) => !figures.includes(i));

  // What the figures are: their heading says it, or their sign, or else the title
  const heading = crossed ? shared.join(", ") : headings[best] ?? "";
  const hasSign = version.lines.some(({ cells }) => /\d ?%$/.test(cells[crossed ? ofCases[0] : best] ?? ""));
  const said = !crossed && isEnergy(best) && figuresOf(heading) === null ? "mean" : figuresOf(heading) ?? (hasSign ? "share" : null);
  const isPercent = reading.percent ?? (said === "share" || (said !== "mean" && !/nombre|number|effectif|count/i.test(heading) && inPercents.test(table.around)));
  const kind = isPercent ? "share" : said ?? (about === "mean" || /euros?\b|€/i.test(`${table.around} ${heading}`) ? "mean" : null);
  const role = reading.oneCase ? undefined : reading.roles[crossed ? keys.length + 1 : best];
  const isMean = role?.startsWith("mean:") ?? kind === "mean";
  const isRated = role === undefined && isRate(`${table.around} ${heading}`) && !sharesAll(version, best);
  const counting = isMean ? [] : crossed ? ofCases : best >= 0 ? [best] : [];
  const sort = (addsUp: boolean) => sortLines(version, counting, isPercent, addsUp, reading.lines);
  // The parts of the homes heated with oil, by type of home, are far from 100 all together
  const canBeOneCase = !crossed && !isMean && isPercent && best >= 0 && version.lines.every(({ cells }) => { const share = numberOf(cells[best]) ?? 0; return share >= 0 && share <= 100; });
  const isFar = (sum: number | null) => sum !== null && (sum < 80 || sum > 120);
  const oneCase = canBeOneCase && (reading.oneCase ?? (role === undefined && (isRated || isFar(sort(true).wrongWhole))));
  const sorted = sort(!oneCase && !isRated && role !== "proportion");
  const place = crossed || oneCase ? keys.length + 1 : best;
  if (!sorted.wrongTotal && crossed && !isMean && !isRated) sorted.wrongTotal = wrongAcross(headings, sorted, ofCases, figures);

  const inLines = crossed
    ? [
      { line: 0, cells: [...keys.map((i) => headings[i]), "", heading || t.maker.table.figures] },
      ...sorted.read.flatMap(({ line, cells }) => ofCases.filter((i) => !isMissing(cells[i])).map((i) => ({ line, cells: [...keys.map((key) => cells[key]), caseOf(i), cells[i]] }))),
    ]
    : oneCase
      ? [
        { line: 0, cells: [...keys.map((i) => headings[i]), "", heading] },
        ...sorted.read.flatMap(({ line, cells }) => {
          const share = numberOf(cells[best]);
          const shares = share === null ? [cells[best], cells[best]] : [share, 100 - share].map((one) => String(Number(one.toPrecision(12))));
          return shares.map((one, i) => ({ line, cells: [...keys.map((key) => cells[key]), i === 0 ? t.maker.table.yes : t.maker.table.no, one] }));
        }),
      ]
      : [{ line: 0, cells: headings }, ...sorted.read];
  const toName = inLines[0].cells.flatMap((name, i) => (name === "" ? [i] : []));
  const cells = inLines.map((one, i) => (i === 0 ? one.cells.map((name, column) => reading.names[column]?.trim() ?? name) : one.cells));

  const names = known(inputs).map((column): [string, string] => [nameOf(inputs.description, column, columns).toLowerCase(), column]);
  const roles = (cells.length > 1 ? guess(cells, place, kind, inputs, columns, file) : []).map((guessed, i): Role => {
    // Another column of figures, such as 30 and 9, is not a number of persons
    const isOther = !crossed && !oneCase && i !== place && figures.includes(i);
    const one = reading.roles[i] ?? (isOther && guessed === "new" ? "skip" : guessed);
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
    cells, lines: inLines.slice(1).map(({ line }) => line), roles, toName, parts, versions, year, crossed, canCross, oneCase, canBeOneCase, figure: best, counted, sorted, otherWords,
    empty: table.empty, loose: table.loose, times: reading.times ?? times,
    about: Number(year ?? versions.only ?? yearIn(table.around)) || undefined,
    lacksName: roles.some((one, i) => ["new", "limits:", "mean:"].includes(one) && cells[0][i] === ""),
    notWhole: roles[place] === "count" && counted === 1 && !isPercent && !sharesAll({ ...version, lines: sorted.read }, best) && cells.slice(1).some((row) => !Number.isInteger(numberOf(row[place]) ?? 0)),
    noHeadings: headings.length > 1 && headings.every((one) => one === ""),
    otherTotal: total > A_COUNT && there && Math.abs(total / there - 1) > 0.02 ? { counted: total, households: there } : null,
  };
}

/** Whether the figures of a column are the parts of a whole: they make 100. */
const sharesAll = ({ lines }: PublishedTable, i: number): boolean =>
  Math.abs(lines.filter(({ cells }) => !isTotal(cells[0])).reduce((sum, { cells }) => sum + (numberOf(cells[i] ?? "") ?? 0), 0) - 100) <= 1.5;

/** The column of figures that a population needs: the mean of an energy, how many households, then their share. */
function bestOf(table: PublishedTable, figures: number[], columns: TableColumn[]): number {
  const { headings } = table;
  const rank = (i: number): number => {
    const kind = figuresOf(headings[i]);
    if (energyIn(headings[i], columns) && kind !== "share") return 5;
    if (/population|personnes|persons|people|habitants/i.test(headings[i])) return 0;
    return kind === "count" ? 4 : kind === null ? 3 : kind === "share" ? (sharesAll(table, i) ? 2.5 : 2) : 1;
  };
  const most = Math.max(...figures.map(rank));
  return figures.filter((i) => rank(i) === most).at(most === 2.5 ? 0 : -1) ?? -1;
}

/** The first line whose cases do not add up to its own total, in the column "Total". */
function wrongAcross(headings: string[], { read }: SortedLines, cases: number[], figures: number[]): SortedLines["wrongTotal"] {
  const total = figures.find((i) => isTotal(headings[i]));
  const isWhole = (i: number) => Math.abs(read.reduce((sum, { cells }) => sum + (numberOf(cells[i]) ?? 0), 0) - 100) <= 1.5;
  if (total === undefined || cases.every(isWhole)) return null; // each column shares its own case
  for (const { line, cells } of read) {
    const [said, sum] = [numberOf(cells[total]), Number(cases.reduce((all, i) => all + (numberOf(cells[i]) ?? 0), 0).toPrecision(12))];
    if (said !== null && Math.abs(said - sum) > Math.max(0.1 * cases.length, Number.isInteger(said) ? cases.length : 0)) return { line, words: cells[0], said, sum };
  }
  return null;
}
