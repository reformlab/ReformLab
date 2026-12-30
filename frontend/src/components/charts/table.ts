// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * What a chart is made of: a flat table, one line per bar, box or point, and what each column says.
 * The figures come from the server. A chart, its table and its files show the same lines.
 */

import { escapeCsvField } from "@/utils/save-file";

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

/** For groups without any order of their own. Always given in this order. */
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
  /** Drawn pale: the first of two bars, such as before and after. */
  pale?: boolean;
}

/** A column whose values each have a colour. */
export interface Parts extends Column {
  values: (Part & { value: Value })[];
}

/** An amount that bars measure. */
export type Measure = Column & Partial<Part> & {
  /** Both ends of its range, when it has one. */
  range?: [low: Column, high: Column];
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

/** An axis that holds all the values, and zero, with a mark at each round amount. */
export function scaleOf(
  values: number[], about = 5, withoutZero = false,
): { domain: [low: number, high: number]; ticks: number[] } {
  const start = (withoutZero && values[0]) || 0;
  const low = values.reduce((least, value) => Math.min(least, value), start);
  const high = values.reduce((most, value) => Math.max(most, value), start);
  if (low === high) return { domain: [0, 1], ticks: [0] };
  const rough = (high - low) / about;
  const size = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].map((times) => times * size).find((one) => one >= rough * (1 - 1e-9))!;
  const [first, last] = [Math.ceil(low / step - 1e-6), Math.floor(high / step + 1e-6)];
  return { domain: [low, high], ticks: Array.from({ length: last - first + 1 }, (_, i) => (first + i) * step) };
}

/** Cut a text in lines of at most so many letters, between words. */
export function wrap(text: string, letters: number): string[] {
  return text.split(" ").reduce<string[]>((lines, word) => {
    const last = lines[lines.length - 1];
    if (last !== undefined && `${last} ${word}`.length <= letters) return [...lines.slice(0, -1), `${last} ${word}`];
    return [...lines, word];
  }, []);
}

/** A colour for each value of a column: shades for numbers, which have an order, and different colours for words. */
export function partsOf(column: Column, lines: Line[], others?: Value): Parts {
  const values = valuesOf(lines, column.key).sort((a, b) =>
    (a === others ? 1 : b === others ? -1 : typeof a === "number" && typeof b === "number" ? a - b : 0));
  const shades = values.length > 1 && values.every((value) => typeof value === "number");
  return {
    ...column,
    values: values.map((value, i) => ({
      value,
      name: column.text(value),
      color: value === others ? OTHERS : shades ? SHADES[Math.round((i * (SHADES.length - 1)) / (values.length - 1))] : COLORS[i] ?? OTHERS,
    })),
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
  if (!drawing.parts) return measures.map(({ name, color }, i) => ({ name, color: color ?? COLORS[i] }));
  // With both, the colours are for the parts, and the measures are told apart by being pale or not
  return [...drawing.parts.values, ...measures.map(({ name, pale }) => ({ name, pale, color: OTHERS }))];
}

/** The table as the server gave it: the names of the columns are for programs. */
export function csvOf(lines: Line[]): string {
  const names = Object.keys(lines[0] ?? {});
  return [names, ...lines.map((line) => names.map((name) => line[name]))].map((cells) => cells.map(escapeCsvField).join(",")).join("\n");
}
