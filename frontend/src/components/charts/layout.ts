// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The sizes and places that the charts share. */

import { usePlotArea, useXAxisDomain, useYAxisDomain } from "recharts";

import { brand } from "@/lib/brand-tokens";
import { type Color, type Column, type Drawing, type DrawingOf, type Line, type Part, type Parts, valuesOf } from "./table";

/** Pixels of a letter of the axes, on average, and of a letter of an amount: digits are wide. */
export const LETTER = 6.4;
export const DIGIT = 7.4;
/** Pixels that an amount needs on a bar, with the space before the next one: all but spaces and points are about as wide. */
export const widthOf = (text: string) => [...text].reduce((sum, letter) => sum + (/[\s.,]/.test(letter) ? 3 : 7), 4);
export const HEIGHT = 260;
export const AXIS_TEXT = { fontSize: 12, fill: brand.slate500 };
export const AXIS = { tick: AXIS_TEXT, tickLine: false, axisLine: false } as const;
export const TIP_PLACE = { isAnimationActive: false, wrapperStyle: { zIndex: 10 } } as const;

/** What a chart draws. `panels` are the lines of all the charts that have the same scale, this one among them. */
export interface ChartOf<Form extends Drawing["form"]> {
  lines: Line[];
  panels: Line[][];
  drawing: DrawingOf<Form>;
  width: number;
}

/** The lines of each group, in the order of the table. */
export function groupsOf(lines: Line[], by: Column): { name: string; lines: Line[] }[] {
  return valuesOf(lines, by.key).map((value) => {
    const group = lines.filter((line) => line[by.key] === value);
    return { name: by.text(value, group[0]), lines: group };
  });
}

/** The bars or boxes side by side in a group: one per part, or a single one. */
export const marksOf = (parts: Parts | undefined): (Part & { of: (lines: Line[]) => Line | undefined })[] =>
  parts
    ? parts.values.map(({ value, ...part }) => ({ ...part, of: (lines) => lines.find((line) => line[parts.key] === value) }))
    : [{ name: "", color: { fill: "var(--chart-1)", ink: "white" }, of: (lines) => lines[0] }];

export interface Layout {
  /** Bars go from left to right. */
  lying: boolean;
  thickness: number;
  /** Whether a figure fits at the end of each bar, and next to it. */
  labels: boolean;
  aside: boolean;
}

/** The colour of a bar, or a pale one that hides what is behind it as well. */
export const shadeOf = (color: Color, pale?: boolean) => (pale ? `color-mix(in srgb, ${color.fill} 45%, white)` : color.fill);

/** Room for the texts at the end of the bars, on the sides where there are bars. */
const PAD = { lying: 52, upright: 16 };
function pads([low, high]: readonly [number, number], lying: boolean): [before: number, after: number] {
  const size = lying ? PAD.lying : PAD.upright;
  return [low < 0 ? size : 0, high > 0 ? size : 0];
}
export function padding(domain: [number, number], lying: boolean) {
  const [before, after] = pads(domain, lying);
  return lying ? { left: before, right: after } : { bottom: before, top: after };
}

/** Where an amount is, in pixels, along its axis. For what a chart draws besides its bars. */
export function usePlace(lying: boolean): ((amount: number) => number) | null {
  const plot = usePlotArea();
  const across = useXAxisDomain();
  const up = useYAxisDomain();
  const ends = (lying ? across : up) as [number, number] | undefined;
  if (!plot || !ends) return null;
  const [before, after] = pads(ends, lying);
  const share = (amount: number) => (amount - ends[0]) / (ends[1] - ends[0]);
  return lying
    ? (amount) => plot.x + before + share(amount) * (plot.width - before - after)
    : (amount) => plot.y + plot.height - before - share(amount) * (plot.height - before - after);
}
