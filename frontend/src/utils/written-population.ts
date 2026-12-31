// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * The description of a population and its tables, as the server reads them, changed one piece at a time. What the
 * screen does not show stays as it is in the file. The server alone makes the households and says what is wrong.
 */

import type { LinkedPair, PopulationInputs, TableColumn } from "@/api/types";
import { both, say, t, type Written } from "@/language";
import type { Column } from "./columns";
import { type Cells, columnLimits, type Figures, headingsOf, isMissing, numberOf, readCsv, wholeNumbers, writeCsv } from "./read-table";
import type { Reading } from "./table-reading";
import type { Condition } from "./written-decision";

/** A number of the description, with its source, or the reason why it is supposed. */
export interface WrittenNumber {
  name: string;
  label: Written;
  value: number | null;
  unit: Written;
  /** Its lowest and its highest, or words such as "none, it is counted". */
  range: Written | [number | null | undefined, number | null | undefined];
  source?: Written;
  assumption?: Written;
}

export interface WrittenSource extends Record<string, unknown> {
  id: string;
  title: Written;
  url: string;
  tables?: string[];
}

/** What a characteristic rises with. `order`: its words, from the lowest to the highest. */
export interface WrittenLink { to: string; strength: string; order?: string[] }

/** One step: its first word, with the column that it gives, then its options. */
export interface WrittenStep extends Record<string, unknown> {
  tables?: string[];
  means?: string[];
  when?: Condition;
  link?: WrittenLink | WrittenLink[];
  multiply?: string[];
  by?: string;
  total?: string;
  of?: unknown;
  into?: number;
  classes?: Record<string, unknown>;
}

export interface WrittenPopulation extends Record<string, unknown> {
  id: string;
  title: Written;
  years: number[];
  sources: WrittenSource[];
  assumptions?: WrittenNumber[];
  start: { households?: string; rows: number | null; file?: string };
  steps: WrittenStep[];
  names?: Record<string, Written>;
  values?: Record<string, Record<string, Written>>;
}

export interface Inputs {
  description: WrittenPopulation;
  tables: Record<string, string>;
  /** What the user pasted for a table, and how it was read: to open it again as it was. Only in this browser. */
  pasted?: Record<string, Pasted>;
}

export interface Pasted {
  reading: Reading;
  /** For each line of the table, the line of the text that it comes from. */
  lines: number[];
}

export const inputsOf = ({ description, tables }: PopulationInputs): Inputs => ({ description: description as WrittenPopulation, tables });

export const HOUSEHOLDS = "all_households";
export const INCOME = "income";
const FIGURES = ["count", "share", "proportion", "mean"];
const LIMITS = ["from", "to"];
const RESERVED = [...FIGURES, ...LIMITS, "household_id", "household_weight", "none"];

const wordOf = (step: WrittenStep): string => Object.keys(step)[0];
const givenBy = (step: WrittenStep): string => String(step[wordOf(step)]);
const readBy = (step: WrittenStep): string[] => step.tables ?? step.means ?? [];
const isStep = (step: WrittenStep, word: string, column: string) => wordOf(step) === word && givenBy(step) === column;
const linksOf = ({ link = [] }: WrittenStep): WrittenLink[] => [link].flat();
/** The order of the words is said once, in the first link. */
function withLinks(step: WrittenStep, links: WrittenLink[], order = linksOf(step)[0]?.order): WrittenStep {
  const said = links.map(({ to, strength }, i) => ({ to, strength, ...(i === 0 && order ? { order } : {}) }));
  return { ...step, link: said.length > 1 ? said : said.at(0) };
}

/** Letters without accents, digits and "_": "Type de logement" becomes "type_de_logement". */
function idOf(words: string, taken: string[]): string {
  const start = words.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 30) || "table";
  let [id, number] = [start, 1];
  while (taken.includes(id)) id = `${start}_${++number}`;
  return id;
}

// --- What a description says ------------------------------------------------------------------------------

/** The columns that the households get, one after the other, without those only checked. */
export const columnsOf = ({ steps }: WrittenPopulation): string[] =>
  steps.flatMap((step) => (wordOf(step) === "check" ? [] : wordOf(step) === "match" && Array.isArray(step.copy) ? (step.copy as string[]) : [givenBy(step)]));

export const nameOf = ({ names = {} }: WrittenPopulation, column: string, columns: TableColumn[]): string =>
  say(names[column] ?? columns.find(({ name }) => name === column)?.label ?? column);

export const numberNamed = ({ assumptions = [] }: WrittenPopulation, name: string | undefined) => assumptions.find((one) => one.name === name);

const READ = new WeakMap<Inputs["tables"], Map<string, string[]>>();

/** The cells under a heading, once each. The tables are read again only when one changes. */
function cellsUnder({ tables }: Inputs, files: string[], heading: string): string[] {
  const read = READ.get(tables) ?? new Map<string, string[]>();
  READ.set(tables, read);
  const asked = [heading, ...files].join("|");
  if (!read.has(asked)) {
    read.set(asked, [...new Set(files.flatMap((file) => {
      const [headings = [], ...rows] = readCsv(tables[file] ?? "");
      const place = headings.indexOf(heading);
      return place < 0 ? [] : rows.map((row) => row[place]);
    }))]);
  }
  return read.get(asked)!;
}

/** What a characteristic can be for a household, in the order of its first table. */
export function wordsOf(inputs: Inputs, column: string): string[] {
  const steps = inputs.description.steps.filter((step) => givenBy(step) === column && wordOf(step) !== "check");
  if (steps.length === 0) return cellsUnder(inputs, Object.keys(inputs.tables), column); // tables read it, and its own is to come
  return steps.flatMap((step) => (
    wordOf(step) === "band" ? Object.keys(step.classes ?? {})
      : wordOf(step) === "rank" ? Array.from({ length: Number(step.into) }, (_, i) => String(i + 1))
        : wordOf(step) === "add" ? cellsUnder(inputs, readBy(step), column) : []
  ));
}

/** The same words, and their translations, in small letters, as the tables other than this one give them. */
export function wordsWithout(inputs: Inputs, column: string, file: string | undefined): string[] {
  return wordsOf(without(inputs, file), column).flatMap((word) => [word, ...Object.values(inputs.description.values?.[column]?.[word] ?? {}).map(String)]).map((word) => word.toLowerCase());
}

/** Whether a characteristic can rise: an amount, or a number. */
export function isNumber(inputs: Inputs, column: string): boolean {
  const words = wordsOf(inputs, column);
  return words.length === 0 || words.every((word) => numberOf(word) !== null);
}

/** What a condition can ask: the characteristics that have a few values. */
export const conditionColumns = (inputs: Inputs, columns: TableColumn[]): Column[] =>
  columnsOf(inputs.description).flatMap((name) => {
    const words = wordsOf(inputs, name);
    const said = inputs.description.values?.[name] ?? {};
    return words.length === 0 ? [] : [{
      name,
      title: nameOf(inputs.description, name, columns),
      values: words.map((word) => ({ value: numberOf(word) ?? word, title: say(said[word] ?? word) })),
    }];
  });

/** What a step needs to be there before it, and the table that needs it. A check needs the column that it is about. */
function neededBy({ tables }: Inputs, step: WrittenStep): { name: string; file?: string }[] {
  const { of, when = {}, multiply = [], counted, separately_by, per } = step;
  const named = [
    ...Object.keys(when), ...multiply, ...linksOf(step).map(({ to }) => to), ...(typeof of === "string" ? [of] : of ? Object.keys(of) : []),
    ...[counted, separately_by, per].filter((name) => typeof name === "string"),
  ];
  const read = readBy(step).flatMap((file) => headingsOf(tables[file] ?? "").map((name) => ({ name, file })));
  const isOwn = (name: string) => name === givenBy(step) && wordOf(step) !== "check";
  return [...named, ...(wordOf(step) === "check" ? [givenBy(step)] : [])].map((name): { name: string; file?: string } => ({ name })).concat(read)
    .filter(({ name }) => name !== "" && !isOwn(name) && !FIGURES.includes(name) && !LIMITS.includes(name));
}

/** The characteristics that a table reads, and that no step gives. */
export const lacking = (inputs: Inputs): string[] => {
  const given = columnsOf(inputs.description);
  const needed = inputs.description.steps.flatMap((step) => neededBy(inputs, step)).map(({ name }) => name);
  return [...new Set(needed)].filter((name) => !given.includes(name));
};

/** The characteristics that a table can be about: those of the households, and those that wait for their own table. */
export const known = (inputs: Inputs): string[] => [...columnsOf(inputs.description), ...lacking(inputs)];

/** The same steps, each one after those that it reads. A good order does not change. */
function inOrder(inputs: Inputs): Inputs {
  const { description } = inputs;
  const all = columnsOf(description);
  const [left, steps, there] = [[...description.steps], [] as WrittenStep[], new Set<string>()];
  while (left.length > 0) {
    // A table that counts gives its columns one after the other: the first ones do not wait for the next ones
    const isNext = (step: WrittenStep, name: string, file: string | undefined) => file !== undefined && wordOf(step) === "add"
      && ["count", givenBy(step)].every((heading) => headingsOf(inputs.tables[file] ?? "").includes(heading))
      && left.slice(left.indexOf(step)).some((other) => isStep(other, "add", name) && readBy(other).includes(file));
    const waits = (step: WrittenStep) => neededBy(inputs, step).some(({ name, file }) => all.includes(name) && !there.has(name) && !isNext(step, name, file));
    const next = left.find((step) => !waits(step));
    if (!next) return inputs; // two steps wait for each other: the server says which
    left.splice(left.indexOf(next), 1);
    steps.push(next);
    columnsOf({ ...description, steps: [next] }).forEach((name) => there.add(name));
  }
  return { ...inputs, description: { ...description, steps } };
}

/** What a file of the description holds and the screen does not show, by its word in the file. */
export function notShown({ start, steps, rules, warnings, columns }: WrittenPopulation): string[] {
  const more = ["partial", "separately_by", "counted", "highest", "mean_at_top", "threshold_by"];
  const words = steps.flatMap((step) => [...["match", "mix"].filter((word) => word === wordOf(step)), ...more.filter((word) => word in step)]);
  return [...new Set([...(start.file ? ["start: file"] : []), ...words, ...(Array.isArray(rules) && rules.length > 0 ? ["rules"] : []), ...(warnings ? ["warnings"] : []), ...(columns ? ["columns"] : [])])];
}

// --- A new population -------------------------------------------------------------------------------------

const today = () => new Date().toISOString().slice(0, 10);

export const emptySource = (sources: WrittenSource[]): WrittenSource => {
  const taken = sources.map(({ id }) => id);
  const letters = [..."ABCDEFGHIJKLMNOPQRSTUVWXYZ"];
  return { id: letters.find((letter) => !taken.includes(letter)) ?? `S${taken.length}`, title: "", url: "", published: "", downloaded: today(), licence: "", tables: [] };
};

export const emptyPopulation = (): Inputs => ({
  description: {
    id: "population",
    title: "",
    description: both(() => t.maker.madeOnScreen),
    years: [],
    sources: [],
    assumptions: [{ name: HOUSEHOLDS, label: both(() => t.maker.householdsInAll), value: null, unit: both(() => t.units.household), range: [undefined, undefined], source: "" }],
    start: { households: HOUSEHOLDS, rows: 10_000 },
    steps: [],
  },
  tables: {},
});

/** What makes the households, without the name: a new name does not make them older. */
export const madeFrom = ({ description, tables }: Inputs): string => JSON.stringify([{ ...description, id: "", title: "" }, tables]);

/** A refusal that names the lines of a file, with those of the text that the user pasted for it. */
export function inPasted(words: string, lines: number[] | undefined): string {
  return !lines ? words : words.replace(/\b(lines?|lignes?) (\d+(?:(?:, | and | et )\d+\b(?! (?:more|autres)))*)/g, (_, word: string, numbers: string) => {
    const found = [...new Set(numbers.match(/\d+/g)!.map((one) => lines[Number(one) - 2] ?? Number(one)))]; // the first line of a file is its headings
    const last = / (?:and|et) /.exec(numbers)?.[0] ?? ", ";
    return `${found.length > 1 ? word : word.replace(/s$/, "")} ${[found.slice(0, -1).join(", "), String(found.at(-1))].filter(Boolean).join(last)}`;
  });
}

/** What the server reads: no range left half empty, and words where the user gave none. */
export function sent({ description, tables }: Inputs): Inputs {
  const none = both(() => t.maker.notGiven);
  const range = (one: WrittenNumber): WrittenNumber["range"] => {
    if (!Array.isArray(one.range)) return one.range;
    const [low, high] = one.range;
    return low == null && high == null ? none : [low ?? one.value, high ?? one.value];
  };
  return {
    description: {
      ...description,
      id: idOf(say(description.title), []).replaceAll("_", "-"),
      sources: description.sources.map((source) => ({ ...source, published: source.published || none, licence: source.licence || none })),
      assumptions: description.assumptions?.map((one) => ({ ...one, range: range(one) })),
    },
    tables,
  };
}

/** Whether every box that must be filled is: the server says the rest. */
export const isComplete = ({ description: { title, years, sources, assumptions = [], start } }: Inputs): boolean =>
  say(title) !== "" && years.length > 0 && years[0] > 1000 && start.rows != null && start.rows > 0
  && sources.every((source) => say(source.title) !== "" && source.url !== "")
  && assumptions.every(({ value, range, source, assumption }) => value !== null && say(source ?? assumption ?? "") !== "" && !(Array.isArray(range) && range.includes(null)));

// --- A table ----------------------------------------------------------------------------------------------

/**
 * What a column of a table is: `new` is one more characteristic, `is:heating` one that is known. `limits:`, `from:`
 * and `to:` are about an amount, `groups:` about equal groups of it from the lowest, and `mean:` gives its mean.
 * `limits:` and `mean:` alone are about a new amount, called as the heading.
 */
export type Role = "skip" | "new" | "count" | "share" | "proportion" | `${"is" | "limits" | "from" | "to" | "groups" | "mean"}:${string}`;

export interface TableRead {
  /** The name of its file, when it is changed. */
  file?: string;
  cells: Cells;
  roles: Role[];
  source: WrittenSource;
  /** Only to check the households. */
  aside: boolean;
  /** 12 for an income given by month, 1000 when it is in thousands. */
  times: number;
  /** 1000 when the households are in thousands. */
  counted?: number;
  /** The year that it is about. */
  year?: number;
  /** What the user pasted, and the line of each line. */
  pasted?: Pasted;
}

const under = (cells: Cells, place: number): string[] => [...new Set(cells.slice(1).map((row) => row[place] ?? ""))];
export const isFigure = (role: Role) => ["count", "share", "proportion"].includes(role) || role.startsWith("mean:");

/** What each column most probably is, with figures of this kind in one of them. The user sees it, and corrects it. */
export function guess(cells: Cells, figures: number, kind: Figures | null, inputs: Inputs, columns: TableColumn[], file?: string): Role[] {
  const { description } = inputs;
  const headings = cells[0] ?? [];
  // What a table of the description gives without naming it: the amount of its limits, or of its means
  const readers = description.steps.filter((step) => file !== undefined && readBy(step).includes(file));
  const amount = readers.map(givenBy).find((name) => !headings.includes(name));
  const roles = headings.map((heading, i): Role => {
    const values = under(cells, i);
    const lower = heading.toLowerCase();
    if (i === figures) return "skip"; // see below: it depends on the others
    if (LIMITS.includes(lower)) return `${lower as "from" | "to"}:${amount ?? INCOME}`;
    const same = known(inputs).find((name) => name === heading || nameOf(description, name, columns).toLowerCase() === lower);
    if (same) return columnLimits(values) && !values.some((value) => wordsOf(inputs, same).includes(value)) ? `limits:${same}` : `is:${same}`;
    // Not a standard of living: it is the income divided by the consumption units
    const isIncome = /revenu|income/i.test(heading);
    const isStandard = /niveau de vie|standard of living|living standard/i.test(heading);
    if (/d[ée]cile|dixi[èe]me|quintile|quartile|tenth|fifth|cinqui[èe]me/i.test(heading) || values.every((value) => /^[DQ]\d+$/.test(value))) return `groups:${INCOME}`;
    // "Number of persons: 1, 2, 3" is a characteristic. Other figures are not read
    if (values.every((value) => numberOf(value) !== null || isMissing(value)) && !wholeNumbers(values)) return "skip";
    return (isIncome || isStandard) && columnLimits(values) ? (isStandard ? "limits:" : `limits:${INCOME}`) : "new";
  });
  if (figures >= 0) roles[figures] = figureRole(cells, roles, figures, kind, energyIn(headings[figures], columns), amount);
  return roles;
}

function figureRole(cells: Cells, roles: Role[], place: number, kind: Figures | null, energy: string | undefined, amount: string | undefined): Role {
  const heading = cells[0][place].toLowerCase();
  if (heading === "proportion") return heading;
  if (heading === "mean") return `mean:${amount ?? ""}`;
  if (kind === "mean") return `mean:${energy ?? ""}`;
  if (kind === "count" || heading === "share") return kind!;
  if (splitIn(cells, roles, place) !== null) return "share";
  const whole = cells.slice(1).reduce((sum, row) => sum + (numberOf(row[place]) ?? 0), 0);
  return kind === "share" && Math.abs(whole - 100) > 1.5 ? "share" : "count"; // % of all the households count them too
}

/** The energy that a heading names. */
export function energyIn(heading: string, columns: TableColumn[]): string | undefined {
  const words: [RegExp, string][] = [
    [/\bgaz\b|\bgas\b/i, "energy_natural_gas"], [/fioul|heating oil|\boil\b/i, "energy_heating_fuel"],
    [/gazole|diesel/i, "energy_transport_diesel"], [/essence|petrol/i, "energy_transport_fuel"],
  ];
  const [, energy] = words.find(([word]) => word.test(heading)) ?? [];
  return columns.some(({ name }) => name === energy) ? energy : undefined;
}

/** The column whose cases share each group: their figures add up to 100, or to 1. The last one when several do. */
function splitIn(cells: Cells, roles: Role[], figures: number): number | null {
  const keys = roles.flatMap((role, i) => (i === figures || role === "skip" ? [] : [i]));
  const amount = (i: number) => /^(from|to):/.test(roles[i]);
  const found = keys.filter((place) => {
    const totals = new Map<string, number>();
    for (const row of cells.slice(1)) {
      const group = keys.filter((key) => key !== place && !(amount(place) && amount(key))).map((key) => row[key]).join("|");
      totals.set(group, (totals.get(group) ?? 0) + (numberOf(row[figures]) ?? NaN));
    }
    return [...totals.values()].every((total) => Math.abs(total - 100) <= 1 || Math.abs(total - 1) <= 0.01);
  });
  return found.at(-1) ?? null;
}

/** What a table gives, and by which characteristics: the words of the screen. Null when it lacks something. */
export function summary(read: TableRead, inputs: Inputs, columns: TableColumn[]): { gives: string; by: string[] } | null {
  const made = withTable(inputs, read, columns);
  if (!made) return null;
  const { description } = made.inputs;
  return { gives: nameOf(description, made.gives, columns), by: made.by.map((name) => nameOf(description, name, columns)) };
}

/** The same table with one column for the limits: "15000 – 30000" for a column "from" and a column "to". */
function inRanges({ cells, roles }: TableRead): Pick<TableRead, "cells" | "roles"> {
  const [from, to] = LIMITS.map((end) => roles.findIndex((role) => role.startsWith(`${end}:`)));
  if (from < 0 || to < 0) return { cells, roles };
  const range = (row: string[]) => (row[from] === "" ? `< ${row[to]}` : row[to] === "" ? `≥ ${row[from]}` : `${row[from]} – ${row[to]}`);
  return {
    cells: cells.map((row, i) => row.map((cell, place) => (place !== from ? cell : i === 0 ? t.maker.range : range(row)))),
    roles: roles.map((role, i): Role => (i === from ? `limits:${roles[from].split(":")[1]}` : i === to ? "skip" : role)),
  };
}

/**
 * The description with one table more, or with this one changed: its cells written as the server reads them, and the
 * steps that read it. Null when no column holds figures, or when nothing says what they are about.
 */
export function withTable(inputs: Inputs, read: TableRead, columns: TableColumn[]): { inputs: Inputs; file: string; gives: string; by: string[] } | null {
  const { source, aside, times, counted = 1 } = read;
  const { cells, roles } = inRanges(read);
  const figures = roles.findIndex(isFigure);
  if (figures < 0) return null;
  const base = without(inputs, read.file);
  const description = structuredClone(base.description);
  const given = new Set(columnsOf(description));
  const names = { ...description.names };
  const values = { ...description.values };
  const about = roles.map((role) => role.split(":")[1] ?? "");
  const taken = () => [...RESERVED, ...given, ...Object.keys(names), ...columns.map(({ name }) => name)];
  const newColumn = (heading: string): string => {
    const id = idOf(heading, taken());
    names[id] = heading;
    return id;
  };

  // The amount that a mean, or limits, are about
  const amountOf = (i: number) => (about[i] ||= newColumn(cells[0][i]));
  if (roles[figures].startsWith("mean:")) amountOf(figures);
  const isMean = roles[figures].startsWith("mean:");
  const limited = roles.findIndex((role) => role.startsWith("limits:"));
  const split = isMean ? null : roles[figures] === "count" ? limited : splitIn(cells, roles, figures) ?? roles.map((role, i) => i !== figures && role !== "skip").lastIndexOf(true);
  // Limits give the amount when the figures are spread over them. Else they are a class of it
  const byLimits = split !== null && split >= 0 && split === limited;
  if (byLimits) amountOf(limited);

  const written: { heading: string; cells: (string | number | null)[] }[] = [];
  const rows = cells.slice(1);
  let steps = description.steps;
  roles.forEach((role, i) => {
    const column = rows.map((row) => row[i] ?? "");
    const kind = role.split(":")[0];
    if (i === figures) {
      const inFull = (number: number) => Number((number * (role === "count" ? counted : 1)).toPrecision(12)); // 1630.106 x 1000 is not exact
      written.push({ heading: isMean ? "mean" : role, cells: column.map((cell) => { const number = numberOf(cell); return number === null ? cell : inFull(number); }) });
    } else if (kind === "new" || kind === "is") {
      const id = kind === "is" ? about[i] : (about[i] = newColumn(cells[0][i]));
      const numbers = wholeNumbers([...new Set(column)]);
      const here = wordsOf(base, id);
      if (numbers && (here.length === 0 || here.every((word) => numberOf(word) !== null))) {
        written.push({ heading: id, cells: column.map((cell) => numbers.get(cell) ?? cell) });
        const said = [...numbers].filter(([cell, number]) => cell !== String(number));
        if (said.length > 0) values[id] = { ...Object.fromEntries(said.map(([cell, number]) => [number, cell])), ...values[id] };
      } else {
        // The same word as in the other tables, or as its translation
        const words = here.flatMap((word) => [word, ...Object.values(values[id]?.[word] ?? {}).map(String)].map((said): [string, string] => [said.toLowerCase(), word]));
        const known = new Map(words);
        written.push({ heading: id, cells: column.map((cell) => known.get(cell.toLowerCase()) ?? cell) });
      }
    } else if (kind === "groups") {
      const [groups, of] = [[...new Set(column)], about[i]];
      const made = steps.find((step) => wordOf(step) === "rank" && step.of === of && step.into === groups.length);
      const id = made ? givenBy(made) : newColumn(t.maker.groups(cells[0][i], groups.length));
      about[i] = id;
      if (!made) steps = [...steps, { rank: id, of, into: groups.length }];
      const order = groups.every((group) => numberOf(group) !== null) ? [...groups].sort((one, other) => numberOf(one)! - numberOf(other)!) : groups;
      written.push({ heading: id, cells: column.map((cell) => order.indexOf(cell) + 1) });
    } else if (kind === "limits" && byLimits) {
      const limits = columnLimits([...new Set(column)]);
      LIMITS.forEach((heading, end) => {
        written.push({ heading, cells: column.map((cell) => { const limit = limits?.get(cell)?.[end]; return limits ? (limit == null ? null : limit * times) : cell; }) });
      });
    } else if (kind === "limits") {
      const [of, limits] = [amountOf(i), columnLimits([...new Set(column)])];
      const classes = Object.fromEntries([...new Set(column)].map((cell) => [cell, (limits?.get(cell)?.[0] ?? 0) * times]));
      const made = steps.find((step) => wordOf(step) === "band" && step.of === of && JSON.stringify(Object.keys(step.classes ?? {}).sort()) === JSON.stringify(Object.keys(classes).sort()));
      const id = made ? givenBy(made) : newColumn(`${nameOf({ ...description, names }, of, columns)} (${t.maker.classes})`);
      about[i] = id;
      if (!made) steps = [...steps, { band: id, of, classes }];
      written.push({ heading: id, cells: column });
    }
  });

  const isKey = (role: Role, i: number) => i !== figures && role !== "skip" && !(byLimits && i === limited);
  const keys = roles.flatMap((role, i) => (isKey(role, i) ? [about[i]] : []));
  const gives = isMean ? about[figures] : split !== null && split >= 0 ? about[split] : keys.filter((key) => !given.has(key)).at(-1) ?? lastOf(steps, keys);
  if (!gives) return null;
  const by = keys.filter((key) => key !== gives);

  const file = read.file ?? `${idOf([gives, ...by.slice(0, 2)].join("_by_"), Object.keys(base.tables).map((name) => name.replace(/\.csv$/, "")))}.csv`;
  const table = writeCsv([written.map(({ heading }) => heading), ...rows.map((_, row) => written.map((column) => String(column.cells[row] ?? "")))]);
  const own = steps.find((step) => isStep(step, "add", gives) || isStep(step, "amount", gives));
  if (aside) {
    steps = [...steps, { check: gives, tables: [file], ...(own?.when ? { when: own.when } : {}) }];
  } else if (isMean) {
    steps = own ? steps.map((step) => (step === own ? { amount: gives, ...(step.when ? { when: step.when } : {}), means: [...(step.means ?? []), file] } : step))
      : [...steps, { amount: gives, means: [file] }];
  } else {
    // A table that counts gives first what the others do not, and what it gave before it was changed
    const gave = inputs.description.steps.filter((step) => wordOf(step) === "add" && readBy(step).includes(file)).map(givenBy);
    const first = roles[figures] === "count" ? by.filter((key) => gave.includes(key) || (!given.has(key) && !steps.some((step) => givenBy(step) === key))) : [];
    const isOpen = byLimits && /,(?=,|\n)|^,/.test(table);
    const files = { ...base.tables, [file]: table };
    for (const name of [...first, gives]) {
      const there = steps.find((step) => isStep(step, "add", name));
      steps = there ? steps.map((step) => (step === there ? { ...step, tables: wholeFirst(files, name, [...(step.tables ?? []), file]) } : step))
        : [...steps, { add: name, tables: [file], ...(name === gives && isOpen ? { shape: "logistic" } : {}) }];
    }
  }
  const listed = description.sources.some(({ id }) => id === source.id) ? description.sources : [...description.sources, { ...source, tables: [] }];
  const before = inputs.description.sources.find(({ id }) => id === source.id)?.tables ?? [];
  const sources = listed.map((one) => (one.id === source.id ? { ...source, tables: before.includes(file) ? before : [...(one.tables ?? []), file] } : one));
  const used = sources.filter(({ tables }) => tables === undefined || tables.length > 0);
  const years = description.years.length === 0 && read.year ? [read.year] : description.years;
  const next: Inputs = { description: { ...description, sources: used, steps: steps.filter(isKept), names, values, years }, tables: { ...base.tables, [file]: table }, pasted: base.pasted };
  if (read.pasted) {
    // Opened again, each column is what it has become: a new characteristic is known from now on
    const known = (role: Role, i: number): Role => (role === "new" ? `is:${about[i]}` : /^(limits|mean):$/.test(role) ? `${role}${about[i]}` as Role : role);
    next.pasted = { ...base.pasted, [file]: { ...read.pasted, reading: { ...read.pasted.reading, roles: Object.fromEntries(read.roles.map((role, i) => [i, known(role, i)])) } } };
  }
  const total = roles[figures] === "count" ? rows.reduce((sum, row) => sum + (numberOf(row[figures] ?? "") ?? 0) * counted, 0) : 0;
  return { inputs: withHouseholds(inOrder(next), total, both(() => t.maker.totalIn(say(source.title), file))), file, gives, by };
}

/** The tables of an amount, first those about all the households: they give the curve between the limits. */
function wholeFirst(tables: Record<string, string>, name: string, files: string[]): string[] {
  const isWhole = (file: string) => headingsOf(tables[file] ?? "").every((heading) => heading === name || FIGURES.includes(heading) || LIMITS.includes(heading));
  const hasLimits = files.every((file) => headingsOf(tables[file] ?? "").includes(LIMITS[0]));
  return hasLimits ? [...files.filter(isWhole), ...files.filter((file) => !isWhole(file))] : files;
}

/** From here on, a table counts households: under it, it may count them in %. */
export const A_COUNT = 1000;

/** How many households there are, as the first table that counts them says, until the user gives another number. */
function withHouseholds(inputs: Inputs, total: number, source: Written): Inputs {
  const name = inputs.description.start.households ?? HOUSEHOLDS;
  const number = numberNamed(inputs.description, name);
  return total > A_COUNT && number?.value === null ? withNumber(inputs, name, { value: total, source }) : inputs;
}

const lastOf = (steps: WrittenStep[], columns: string[]): string | undefined =>
  steps.map(givenBy).filter((name) => columns.includes(name)).at(-1);

/** A step that only read a table that is gone says nothing any more. */
const isKept = (step: WrittenStep): boolean => !(["add", "check"].includes(wordOf(step)) && step.tables?.length === 0) && step.means?.length !== 0;

/** The description without a table, and with the steps that read it: they keep their options for the one that replaces it. */
function without(inputs: Inputs, file: string | undefined): Inputs {
  if (file === undefined) return inputs;
  const { description, tables } = inputs;
  const left = (files: string[] | undefined) => files?.filter((name) => name !== file);
  const others = <Kept,>(all: Record<string, Kept> = {}) => Object.fromEntries(Object.entries(all).filter(([name]) => name !== file));
  return {
    pasted: inputs.pasted && others(inputs.pasted),
    description: {
      ...description,
      sources: description.sources.map((source) => ({ ...source, tables: left(source.tables) })),
      steps: description.steps.filter((step) => !(wordOf(step) === "check" && step.tables?.length === 1 && step.tables[0] === file))
        .map((step) => ({ ...step, ...(step.tables ? { tables: left(step.tables) } : {}), ...(step.means ? { means: left(step.means) } : {}) })),
    },
    tables: others(tables),
  };
}

/** The description without a table, nor the links and the sources that nothing uses any more. */
export function withoutTable(inputs: Inputs, file: string): Inputs {
  const next = without(inputs, file);
  const steps = next.description.steps.filter(isKept);
  const given = steps.map(givenBy);
  return tidy({
    ...next,
    description: {
      ...next.description,
      sources: next.description.sources.filter(({ tables }) => tables === undefined || tables.length > 0),
      steps: steps.map((step) => withLinks(step, linksOf(step).filter(({ to }) => given.includes(to)))),
    },
  });
}

/** Without the numbers that no step names any more, nor the options left empty. */
function tidy({ description, ...others }: Inputs): Inputs {
  const steps = description.steps.map((step) => Object.fromEntries(Object.entries(step).filter(([, value]) => value !== undefined)) as WrittenStep);
  const read = JSON.stringify([description.start, steps]);
  return { description: { ...description, steps, assumptions: description.assumptions?.filter(({ name }) => read.includes(`"${name}"`)) }, ...others };
}

// --- Its numbers, its energies and its links --------------------------------------------------------------

export const withNumber = ({ description, ...others }: Inputs, name: string, change: Partial<WrittenNumber>): Inputs => ({
  description: { ...description, assumptions: description.assumptions?.map((one) => (one.name === name ? { ...one, ...change } : one)) },
  ...others,
});

export const withDescription = ({ description, ...others }: Inputs, change: Partial<WrittenPopulation>): Inputs => ({ description: { ...description, ...change }, ...others });

export const amountsOf = ({ steps }: WrittenPopulation): WrittenStep[] => steps.filter((step) => wordOf(step) === "amount");
export const amountName = (step: WrittenStep): string => givenBy(step);

/** How an amount is given: by the mean of a table, by a total to share out, or so much for each. Null when it is another way. */
export function howGiven({ means, total, by, multiply = [], threshold_by }: WrittenStep): "means" | "total" | "each" | null {
  if (threshold_by || multiply.length > 1 || [means, total, by].filter(Boolean).length !== 1) return null;
  return means ? (multiply.length > 0 ? null : "means") : total ? "total" : "each";
}

/** An amount given another way, with an empty number to fill, or with other households. */
export function withAmount(inputs: Inputs, column: string, how: { by: "total" | "each"; multiply?: string } | { when: Condition | undefined }, columns: TableColumn[]): Inputs {
  const { description } = inputs;
  const there = description.steps.find((step) => isStep(step, "amount", column));
  if ("when" in how) {
    return tidy(withDescription(inputs, { steps: description.steps.map((step) => (step === there ? { ...step, when: how.when } : step)) }));
  }
  const name = `${column}_${how.by}`;
  const per = how.multiply;
  const label = both(() => {
    const energy = nameOf(description, column, columns);
    return how.by === "total" ? t.maker.totalOf(energy) : per ? t.maker.eachOf(energy, nameOf(description, per, columns)) : t.maker.eachHousehold(energy);
  });
  const unit = columns.find((one) => one.name === column)?.unit ?? "";
  const old = numberNamed(description, name);
  const number: WrittenNumber = old ? { ...old, label } : { name, label, value: null, unit, range: [undefined, undefined], source: "" };
  const step: WrittenStep = { amount: column, when: there?.when, ...(per ? { multiply: [per] } : {}), [how.by === "total" ? "total" : "by"]: name };
  const next = withDescription(inputs, {
    steps: there ? description.steps.map((one) => (one === there ? step : one)) : [...description.steps, step],
    assumptions: [...(description.assumptions ?? []).filter((one) => one.name !== name), number],
  });
  return inOrder(tidy(next));
}

export const withoutAmount = (inputs: Inputs, column: string): Inputs =>
  tidy(withDescription(inputs, { steps: inputs.description.steps.filter((step) => !isStep(step, "amount", column)) }));

/** The characteristic of a pair that can follow the other one, a number. Null when both hold words. */
export function linkOf(inputs: Inputs, { columns: [one, other] }: LinkedPair): { column: string; to: string } | null {
  const { steps } = inputs.description;
  const can = (column: string, to: string) => {
    const step = steps.find((some) => isStep(some, "add", column));
    if (!step || !isNumber(inputs, to)) return false;
    // Not when the other one is made from this one
    const linked = inOrder(withDescription(inputs, { steps: steps.map((some) => (some === step ? withLinks(some, [...linksOf(some), { to, strength: "" }]) : some)) }));
    const order = columnsOf(linked.description);
    return order.indexOf(to) < order.indexOf(column);
  };
  const ways = [{ column: other, to: one }, { column: one, to: other }];
  return ways.find((way) => linkIn(inputs.description, way)) ?? ways.find(({ column, to }) => can(column, to)) ?? null;
}

const linksIn = ({ steps }: WrittenPopulation, column: string) => steps.filter((step) => isStep(step, "add", column)).flatMap(linksOf);
export const linkIn = (description: WrittenPopulation, { column, to }: { column: string; to: string }) => linksIn(description, column).find((link) => link.to === to);
/** The words of a characteristic, from the lowest to the highest. */
export const orderIn = (description: WrittenPopulation, column: string) => linksIn(description, column)[0]?.order;

/** The same description with a link of this strength between two characteristics, or without any. */
export function withLink(inputs: Inputs, { column, to }: { column: string; to: string }, strength: { value: number; range: [number, number] } | null, columns: TableColumn[]): Inputs {
  const { description } = inputs;
  const name = `link_${to}_${column}`;
  const [old, others] = [linkIn(description, { column, to }), linksIn(description, column).filter((one) => one.to !== to)];
  const words = isNumber(inputs, column) ? undefined : orderIn(description, column) ?? wordsOf(inputs, column);
  const link = strength ? { to, strength: old?.strength ?? name } : undefined;
  const next = withDescription(inputs, { steps: description.steps.map((step) => (isStep(step, "add", column) ? withLinks(step, [...others, ...(link ? [link] : [])], words) : step)) });
  if (!link || !strength) return tidy(next);
  const label = both(() => t.maker.linkBetween(nameOf(description, to, columns), nameOf(description, column, columns)));
  const number: WrittenNumber = numberNamed(description, link.strength)
    ?? { name: link.strength, label, value: null, unit: both(() => t.maker.strengthUnit), range: [undefined, undefined], assumption: both(() => t.editor.noSource) };
  // The source of the old number does not hold for the new one
  const changed = { ...number, value: strength.value, range: strength.range, source: undefined, assumption: number.assumption ?? both(() => t.editor.noSource) };
  return inOrder(withDescription(next, { assumptions: [...(description.assumptions?.filter((one) => one.name !== link.strength) ?? []), changed] }));
}

export const withOrder = (inputs: Inputs, column: string, order: string[]): Inputs => withDescription(inputs, {
  steps: inputs.description.steps.map((step) => (isStep(step, "add", column) ? withLinks(step, linksOf(step), order) : step)),
});

/** The files of tables, each with the source that it comes from and what it gives. */
export function tablesOf(inputs: Inputs): { file: string; source: WrittenSource | undefined; gives: string[]; by: string[]; aside: boolean; isSurvey: boolean }[] {
  const { description: { steps, sources, start }, tables } = inputs;
  // In the order of the steps that read them
  const read = [...(start.file ? [start.file] : []), ...steps.flatMap((step) => (wordOf(step) === "match" ? [givenBy(step)] : readBy(step)))];
  return [...new Set([...read, ...Object.keys(tables)])].filter((file) => file in tables).map((file) => {
    const readers = steps.filter((step) => readBy(step).includes(file));
    const gives = readers.map(givenBy);
    const headings = headingsOf(tables[file]);
    return {
      file,
      source: sources.find((source) => source.tables?.includes(file)),
      gives,
      by: headings.filter((name) => !gives.includes(name) && !FIGURES.includes(name) && !LIMITS.includes(name)),
      aside: readers.length > 0 && readers.every((step) => wordOf(step) === "check"),
      isSurvey: start.file === file || steps.some((step) => isStep(step, "match", file)),
    };
  });
}
