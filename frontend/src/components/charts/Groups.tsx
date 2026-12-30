// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * What bars and boxes share: one group after the other along an axis, amounts along the other, zero always there.
 * Groups stand side by side when their names fit under them, and one under the other when they do not, as on a phone.
 */

import type { ReactNode } from "react";
import {
  BarChart,
  CartesianGrid,
  ReferenceLine,
  Tooltip,
  usePlotArea,
  useXAxisDomain,
  useYAxisDomain,
  XAxis,
  YAxis,
} from "recharts";

import { brand } from "@/lib/brand-tokens";
import type { Color, Column, Line, Part, Parts } from "./table";
import { roundTicks, valuesOf, wrap } from "./table";

/** Pixels of a letter of the axes, on average. */
const LETTER = 6.4;
const HEIGHT = 260;
export const AXIS_TEXT = { fontSize: 12, fill: brand.slate500 };
export const AXIS = { tick: AXIS_TEXT, tickLine: false, axisLine: false } as const;
export const TIP_PLACE = { isAnimationActive: false, wrapperStyle: { zIndex: 10 } } as const;

/** One of the bars or boxes of a group: its lines are those of a part, when there are parts. */
export interface Mark {
  name: string;
  color: Color;
  pale?: boolean;
  line: Line | undefined;
}

export interface Group {
  name: string;
  lines: Line[];
}

/** The lines of each group, in the order of the table. */
export function groupsOf(lines: Line[], by: Column): Group[] {
  return valuesOf(lines, by.key).map((value) => ({ name: by.text(value), lines: lines.filter((line) => line[by.key] === value) }));
}

export const partsOf = (parts: Parts | undefined): (Part & { of: (lines: Line[]) => Line | undefined })[] =>
  parts
    ? parts.values.map(({ value, ...part }) => ({ ...part, of: (lines) => lines.find((line) => line[parts.key] === value) }))
    : [{ name: "", color: { fill: "var(--chart-1)", ink: "white" }, of: (lines) => lines[0] }];

export interface Layout {
  /** Bars go from left to right. */
  lying: boolean;
  thickness: number;
  /** Pixels for a text at the end of each bar. */
  room: number;
}

interface GroupsProps<Row extends { name: string }> {
  rows: Row[];
  /** Every amount that the scale must hold. */
  amounts: number[];
  text: Column["text"];
  /** How many bars side by side in each group. */
  beside: number;
  thickest: number;
  width: number;
  tip: (row: Row) => ReactNode;
  children: (layout: Layout) => ReactNode;
}

export function Groups<Row extends { name: string }>({
  rows, amounts, text, beside, thickest, width, tip, children,
}: GroupsProps<Row>) {
  const ticks = roundTicks(amounts, width < 500 ? 4 : 5);
  const widest = Math.max(...ticks.map((tick) => text(tick).length)) * LETTER;
  const longest = Math.max(0, ...rows.map(({ name }) => name.length)) * LETTER;
  const slot = (width - widest - 24) / Math.max(1, rows.length);
  const lying = longest + 6 > slot || slot / beside < 9;
  const thickness = lying ? (beside > 1 ? 12 : 18) : Math.min(thickest, Math.floor((slot * 0.8) / beside) - 2);
  const names = Math.min(longest + 10, width * 0.4);

  const amount = {
    ...AXIS, type: "number" as const, domain: [ticks[0], ticks[ticks.length - 1]] as [number, number], ticks,
    interval: 0 as const, tickFormatter: text, padding: padding(ticks, lying),
  };
  const group = { ...AXIS, type: "category" as const, dataKey: "name", interval: 0 as const };
  return (
    <BarChart
      data={rows}
      width={width}
      height={lying ? rows.length * (beside * (thickness + 2) + 10) + 40 : HEIGHT}
      layout={lying ? "vertical" : "horizontal"}
      margin={{ top: 4, right: lying ? 12 : 4, bottom: 0, left: 0 }}
      barGap={2}
      barCategoryGap={0}
    >
      <CartesianGrid stroke={brand.slate200} vertical={lying} horizontal={!lying} />
      {lying ? <XAxis {...amount} height={24} /> : <XAxis {...group} height={24} />}
      {lying
        ? <YAxis {...group} width={names} tick={<Name letters={Math.floor(names / LETTER)} />} />
        : <YAxis {...amount} width={widest + 12} />}
      <ReferenceLine {...(lying ? { x: 0 } : { y: 0 })} stroke={brand.slate500} />
      <Tooltip
        {...TIP_PLACE}
        cursor={{ fill: brand.slate200, fillOpacity: 0.5 }}
        content={({ active, payload }) => {
          const row = (payload as { payload: Row }[] | undefined)?.[0]?.payload;
          return active && row ? tip(row) : null;
        }}
      />
      {children({ lying, thickness, room: lying ? Infinity : slot / beside })}
    </BarChart>
  );
}

/** Room for the texts at the end of the bars, on the sides where there are bars. */
const PAD = { lying: 52, upright: 16 };
function padding(ticks: number[], lying: boolean) {
  const size = lying ? PAD.lying : PAD.upright;
  const [before, after] = [ticks[0] < 0 ? size : 0, ticks[ticks.length - 1] > 0 ? size : 0];
  return lying ? { left: before, right: after } : { bottom: before, top: after };
}

/** Where an amount is, in pixels, along its axis. For what a chart draws besides its bars. */
export function usePlace(lying: boolean): ((amount: number) => number) | null {
  const plot = usePlotArea();
  const across = useXAxisDomain();
  const up = useYAxisDomain();
  const ends = (lying ? across : up) as [number, number] | undefined;
  if (!plot || !ends) return null;
  const size = lying ? PAD.lying : PAD.upright;
  const [before, after] = [ends[0] < 0 ? size : 0, ends[1] > 0 ? size : 0];
  const share = (amount: number) => (amount - ends[0]) / (ends[1] - ends[0]);
  return lying
    ? (amount) => plot.x + before + share(amount) * (plot.width - before - after)
    : (amount) => plot.y + plot.height - before - share(amount) * (plot.height - before - after);
}

/** The name of a group on the left, on two lines when it is long. */
function Name({ x = 0, y = 0, payload, letters }: { x?: number; y?: number; payload?: { value: string }; letters: number }) {
  const lines = wrap(payload?.value ?? "", letters).slice(0, 2);
  return (
    <text x={x} y={y} textAnchor="end" {...AXIS_TEXT}>
      {lines.map((line, i) => <tspan key={i} x={x} dy={i === 0 ? `${0.35 - (lines.length - 1) * 0.55}em` : "1.1em"}>{line}</tspan>)}
    </text>
  );
}

/** What a chart says of the group under the mouse, or reached with the arrow keys. */
export function Tip({ title, lines }: { title: string; lines: { name: string; text: string; color?: Color; pale?: boolean }[] }) {
  return (
    <div className="rounded border border-slate-200 bg-white p-2 text-xs text-slate-700 shadow-sm">
      <p className="font-semibold">{title}</p>
      {lines.map(({ name, text, color, pale }, i) => (
        <p key={i} className="flex items-center gap-1.5">
          {color ? <Swatch color={color} pale={pale} /> : null}
          <span>{name}</span>
          <span className="ml-auto pl-3 font-medium tabular-nums text-slate-900">{text}</span>
        </p>
      ))}
    </div>
  );
}

export const PALE = 0.45;

export const Swatch = ({ color, pale }: { color: Color; pale?: boolean }) => (
  <span data-swatch className="inline-block h-2.5 w-2.5 shrink-0 rounded-sm" style={{ backgroundColor: color.fill, opacity: pale ? PALE : 1 }} />
);
