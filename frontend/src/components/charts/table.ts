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
  text: (value: Value) => string;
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
export type Measure = Column & Partial<Part>;

interface Bars {
  form: "bars";
  by: Column;
  /** Several of them stand side by side, or on each other. */
  values: Measure[];
  /** One bar per value of this column, for each group. */
  parts?: Parts;
  /** What is put on the same bar. Default: nothing. */
  stacked?: "values" | "parts";
  /** Gains and losses have their own colours. For one measure, without parts. */
  bySign?: boolean;
  /** Columns with both ends of the range of the measure. */
  range?: [low: string, high: string];
}

/** For each group, what 10, 25, 50, 75 and 90% of the households stay below. */
interface Spread {
  form: "spread";
  by: Column;
  /** The names of these five columns, in this order. */
  quantiles: Column[];
  parts?: Parts;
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

/** Round amounts, zero among them, that hold all the values. */
export function roundTicks(values: number[], about = 5): number[] {
  const low = values.reduce((least, value) => Math.min(least, value), 0);
  const high = values.reduce((most, value) => Math.max(most, value), 0);
  if (low === high) return [0, 1];
  const rough = (high - low) / about;
  const size = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].map((times) => times * size).find((one) => one >= rough * (1 - 1e-9))!;
  const [first, last] = [Math.floor(low / step + 1e-6), Math.ceil(high / step - 1e-6)];
  return Array.from({ length: last - first + 1 }, (_, i) => (first + i) * step);
}

/** Cut a text in lines of at most so many letters, between words. */
export function wrap(text: string, letters: number): string[] {
  return text.split(" ").reduce<string[]>((lines, word) => {
    const last = lines[lines.length - 1];
    if (last !== undefined && `${last} ${word}`.length <= letters) return [...lines.slice(0, -1), `${last} ${word}`];
    return [...lines, word];
  }, []);
}

/** The columns of the table that this drawing shows, in the order of a reader. */
export function columnsOf(drawing: Drawing, panels?: Column): Column[] {
  const groups = drawing.form === "points" ? [] : [drawing.by];
  const figures = {
    bars: () => (drawing as Bars).values,
    spread: () => (drawing as Spread).quantiles,
    points: () => [(drawing as Points).x, (drawing as Points).y, ...((drawing as Points).size ? [(drawing as Points).size!] : [])],
  }[drawing.form]();
  return [...(panels ? [panels] : []), ...groups, ...(drawing.parts ? [drawing.parts] : []), ...figures];
}

/** What each colour stands for. Empty when the chart has a single one. */
export function legendOf(drawing: Drawing, signs: [gain: string, loss: string]): Part[] {
  const measures = drawing.form === "bars" && drawing.values.length > 1 ? drawing.values : [];
  if (drawing.form === "bars" && drawing.bySign && !drawing.parts) {
    return [{ name: signs[0], color: GAIN }, { name: signs[1], color: LOSS }];
  }
  // With both, the colours are for the parts, and the measures are told apart by being pale or not
  const second = drawing.parts ? measures.map(({ name, pale }): Part => ({ name, pale, color: OTHERS })) : [];
  return [...(drawing.parts?.values ?? measures.map(({ name, color }, i) => ({ name, color: color ?? COLORS[i] }))), ...second];
}

/** The table as the server gave it: the names of the columns are for programs. */
export function csvOf(lines: Line[]): string {
  const names = Object.keys(lines[0] ?? {});
  return [names, ...lines.map((line) => names.map((name) => line[name]))].map((cells) => cells.map(escapeCsvField).join(",")).join("\n");
}
