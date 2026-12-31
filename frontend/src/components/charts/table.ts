// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * What a chart is made of: a flat table, one line per bar, box or point, and what each column says.
 * The figures come from the server. A chart, its table and its files show the same lines.
 */

export type Value = string | number | boolean | null;
export type Line = Record<string, Value>;

/** A column of the table: its name in words, and how its values are written. */
export interface Column {
  key: string;
  name: string;
  text: (value: Value, line?: Line) => string;
}

/** A colour, and the one of a text written on it. */
export interface Color {
  fill: string;
  ink: "white" | "#0f172a";
}

const dark = (name: string): Color => ({ fill: `var(--chart-${name})`, ink: "white" });
const light = (name: string): Color => ({ fill: `var(--chart-${name})`, ink: "#0f172a" });

/** For groups without any order of their own. Always given in this order: a colour-blind reader tells any two of them apart. */
export const COLORS = [dark("1"), light("2"), dark("3"), light("4"), dark("5")];
/** For numbers: the higher, the darker. */
const SHADES = [light("first"), light("second"), dark("third"), dark("fourth"), dark("last")];
export const OTHERS = light("others");
export const GAIN = dark("gain");
export const LOSS = light("loss");
export const SAME = light("same");

/** A colour of the chart and what it stands for. */
export interface Part {
  name: string;
  color: Color;
  /** Drawn pale: the first of two bars, such as before and after, or what a policy replaces. */
  pale?: boolean;
}

/** A column whose values each have a colour. */
export interface Parts extends Column {
  values: (Part & { value: Value })[];
}

/** An amount that bars measure. */
export type Measure = Column & Partial<Part> & {
  /** Both ends of its range, when it has one. Not drawn on bars that are on each other. */
  range?: [low: Column, high: Column];
  /** Another figure on the same thing, said beside this one under the mouse: how many, for a share. */
  beside?: Column;
  /** How the axis writes round amounts. Default: as the others. */
  tick?: (value: number) => string;
};

interface Bars {
  form: "bars";
  by: Column;
  /** Several of them stand side by side, or on each other. */
  values: Measure[];
  /** One bar per value of this column, for each group. */
  parts?: Parts;
  /** What is put on the same bar. Default: nothing. */
  stacked?: "values" | "parts";
  /** Colours that depend on the figures, such as gains and losses. For one measure, without parts. */
  tones?: { of: (line: Line) => Color; legend: Part[] };
  /** Always one bar under the other. Default: only when the names or the bars do not fit side by side. */
  lying?: boolean;
  /** The groups follow each other, such as bands of incomes: the names of some of them are enough. */
  following?: boolean;
}

/** For each group, what 10, 25, 50, 75 and 90% of the households stay below. */
interface Spread {
  form: "spread";
  by: Column;
  /** The names of these five columns, in this order. */
  quantiles: Column[];
  parts?: Parts;
  lying?: boolean;
  /** The scale can leave zero out: these amounts are not changes. */
  withoutZero?: boolean;
}

interface Points {
  form: "points";
  x: Column;
  y: Column;
  /** What the area of a point follows. */
  size?: Column;
  parts?: Parts;
  /** A line where both amounts are equal. */
  equal?: boolean;
  /** Each point is the next step of the one before: a line joins those of the same colour. */
  joined?: boolean;
}

export type Drawing = Bars | Spread | Points;
export type DrawingOf<Form extends Drawing["form"]> = Extract<Drawing, { form: Form }>;

/** From columns, as the server sends them, to lines. */
export function linesOf(data: Record<string, Value[]>): Line[] {
  const names = Object.keys(data);
  return (data[names[0]] ?? []).map((_, i) => Object.fromEntries(names.map((name) => [name, data[name][i]])));
}

/** The different values of a column, in the order of the lines. */
export const valuesOf = (lines: Line[], key: string): Value[] => [...new Set(lines.map((line) => line[key]))];

/** The smallest amount, 1, 10, 100, 0.1..., that this text tells from zero: 1 for whole euros. */
const smallestOf = (text: (value: number) => string) =>
  Array.from({ length: 24 }, (_, i) => 10 ** (i - 9)).find((amount) => text(amount) !== text(0)) ?? 1;

/**
 * An axis that holds all the values, and zero, with a mark at each round amount.
 * Marks that `text` would write alike say nothing: the axis is longer than that, and tiny amounts look tiny.
 */
export function scaleOf(
  values: number[], text: (value: number) => string, about = 5, withoutZero = false,
): { domain: [low: number, high: number]; ticks: number[] } {
  const start = (withoutZero && values[0]) || 0;
  let low = values.reduce((least, value) => Math.min(least, value), start);
  let high = values.reduce((most, value) => Math.max(most, value), start);
  const shortest = about * smallestOf(text);
  if (high - low < shortest) {
    if (low < 0 && high === 0) low = -shortest;
    else high = low + shortest;
  }
  const rough = (high - low) / about;
  const size = 10 ** Math.floor(Math.log10(rough));
  const marksOf = (step: number) => {
    const [first, last] = [Math.ceil(low / step - 1e-6), Math.floor(high / step + 1e-6)];
    return Array.from({ length: last - first + 1 }, (_, i) => (first + i) * step);
  };
  const steps = [0.5, 1, 2, 5, 10].map((times) => times * size);
  const chosen = steps.findIndex((step) => step >= rough * (1 - 1e-9));
  // One mark alone gives no measure
  const [ticks, closer] = [marksOf(steps[chosen]), marksOf(steps[Math.max(0, chosen - 1)])];
  return { domain: [low, high], ticks: ticks.length > 1 ? ticks : closer };
}

/** Cut a text in lines of at most so many letters, between words. */
export function wrap(text: string, letters: number): string[] {
  return text.split(" ").reduce<string[]>((lines, word) => {
    const last = lines[lines.length - 1];
    if (last !== undefined && `${last} ${word}`.length <= letters) return [...lines.slice(0, -1), `${last} ${word}`];
    return [...lines, word];
  }, []);
}

/**
 * A colour for each value of a column: shades for numbers, which have an order, and different colours for words.
 * `coloured` are the values that have one, in order, even when some are not in these lines: each keeps its own from
 * a chart to the next. The others, such as those put together, are grey and come last.
 */
export function partsOf(column: Column, lines: Line[], coloured = valuesOf(lines, column.key)): Parts {
  const values = valuesOf(lines, column.key);
  const known = [...coloured].sort((a, b) => (typeof a === "number" && typeof b === "number" ? a - b : 0));
  const shades = known.length > 1 && known.every((value) => typeof value === "number");
  const colorOf = (i: number) => (shades ? SHADES[Math.round((i * (SHADES.length - 1)) / (known.length - 1))] : COLORS[i]) ?? OTHERS;
  return {
    ...column,
    values: [
      ...known.flatMap((value, i) => (values.includes(value) ? [{ value, name: column.text(value), color: colorOf(i) }] : [])),
      ...values.filter((value) => !known.includes(value)).map((value) => ({ value, name: column.text(value), color: OTHERS })),
    ],
  };
}

/** The columns that a reader needs to find a line of this drawing, then its figures. */
export function columnsOf(drawing: Drawing, panels?: Column): { groups: Column[]; figures: Column[] } {
  const groups = [panels, drawing.form === "points" ? undefined : drawing.by, drawing.parts];
  const figures = drawing.form === "bars" ? drawing.values.flatMap((value) => [value, ...(value.range ?? [])])
    : drawing.form === "spread" ? drawing.quantiles
      : [drawing.x, drawing.y, drawing.size];
  const known = (column: Column | undefined): column is Column => column !== undefined;
  return { groups: groups.filter(known), figures: figures.filter(known) };
}

/** What each colour stands for. Empty when the chart has a single one. */
export function legendOf(drawing: Drawing, lines: Line[]): Part[] {
  const measures = drawing.form === "bars" && drawing.values.length > 1 ? drawing.values : [];
  if (drawing.form === "bars" && drawing.tones) {
    const { of, legend } = drawing.tones;
    return legend.filter(({ color }) => lines.some((line) => of(line).fill === color.fill));
  }
  if (!drawing.parts) return measures.map(({ name, pale, color }, i) => ({ name, pale, color: color ?? COLORS[i] }));
  // With both, the colours are for the parts, and the measures are told apart by being pale or not
  return [...drawing.parts.values, ...measures.map(({ name, pale }) => ({ name, pale, color: OTHERS }))];
}
