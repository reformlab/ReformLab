// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * What bars and boxes share: one group after the other along an axis, amounts along the other, zero always there.
 * Groups stand side by side when their names fit under them, and one under the other when they do not, as on a phone.
 */

import type { ReactNode } from "react";
import { BarChart, CartesianGrid, ReferenceLine, Tooltip, XAxis, YAxis } from "recharts";

import { brand } from "@/lib/brand-tokens";
import { AXIS, AXIS_TEXT, DIGIT, HEIGHT, LANE, type Layout, LETTER, padsOf, shadeOf, TIP_PLACE } from "./layout";
import { type Color, scaleOf, wrap } from "./table";

/** Pixels between a name and its bar, and for the names whose letters are wider than others. */
const BESIDE_NAME = 16;
/** Pixels of a line of a name. */
const NAME_LINE = 13;

interface GroupsProps<Row extends { name: string }> {
  rows: Row[];
  /** Every amount that the scale must hold. */
  amounts: number[];
  tick: (value: number) => string;
  /** Pixels of the longest text at the end of a bar. */
  label?: number;
  /** Whether some bars have a range. */
  ranged?: boolean;
  lying?: boolean;
  following?: boolean;
  withoutZero?: boolean;
  /** How many bars side by side in each group. */
  beside: number;
  thickest: number;
  width: number;
  tip: (row: Row) => ReactNode;
  children: (layout: Layout) => ReactNode;
}

export function Groups<Row extends { name: string }>({
  rows, amounts, tick, label = 0, ranged = false, beside, thickest, width, tip, children, following = false, withoutZero, ...options
}: GroupsProps<Row>) {
  const widestOf = (marks: number[]) => Math.max(...marks.map((mark) => tick(mark).length)) * DIGIT;
  let { domain, ticks } = scaleOf(amounts, tick, width < 500 ? 4 : 5, withoutZero);
  const widest = widestOf(ticks);
  const longest = Math.max(0, ...rows.map(({ name }) => name.length)) * LETTER;
  const slot = (width - widest - 24) / Math.max(1, rows.length);
  const lying = options.lying === true || (!following && (longest + 6 > slot || slot / beside < 9));
  // Several bars side by side are as wide as their figures, if there is room for them
  const each = Math.floor((slot * 0.86) / beside) - 2;
  const needed = label + (ranged ? LANE.upright : 0);
  const thickness = lying ? (ranged ? 20 : beside > 1 ? 13 : 18) : Math.min(beside > 1 && each >= needed ? Math.max(thickest, needed) : thickest, each);
  const names = Math.min(longest + BESIDE_NAME, width * 0.4);
  const letters = Math.floor((names - BESIDE_NAME) / LETTER);
  const linesOfName = Math.max(1, ...rows.map(({ name }) => wrap(name, letters).length));
  const room = label === 0 ? 8 : lying ? label + 6 : 16;
  // Amounts written from left to right need room for each
  if (lying) {
    const [before, after] = padsOf(domain, room);
    ({ domain, ticks } = scaleOf(amounts, tick, Math.min(5, Math.max(2, Math.floor((width - names - before - after) / (widest + 12)))), withoutZero));
  }
  const [before, after] = padsOf(domain, room);

  const amount = {
    ...AXIS, type: "number" as const, domain, ticks,
    interval: 0 as const, tickFormatter: tick, padding: lying ? { left: before, right: after } : { bottom: before, top: after },
  };
  const group = { ...AXIS, type: "category" as const, dataKey: "name", interval: 0 as const };
  return (
    <BarChart
      key={String(lying)} // another chart: the library would first draw the new bars along the axes of the old ones
      data={rows}
      width={width}
      height={lying ? rows.length * Math.max(beside * (thickness + 2) + 10, linesOfName * NAME_LINE + 6) + 40 : HEIGHT}
      layout={lying ? "vertical" : "horizontal"}
      margin={{ top: 4, right: lying ? 12 : Math.max(4, needed + 4 - (slot + thickness) / 2), bottom: 0, left: 0 }}
      barGap={2}
      barCategoryGap={0}
    >
      <CartesianGrid stroke={brand.slate200} vertical={lying} horizontal={!lying} syncWithTicks />
      {lying ? <XAxis {...amount} height={24} /> : <XAxis {...group} height={24} interval={following ? "preserveStartEnd" : 0} />}
      {lying
        ? <YAxis {...group} width={names} tick={<Name letters={letters} />} />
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
      {children({
        lying,
        thickness,
        labels: lying || (beside > 1 ? each : slot) >= needed,
        room,
      })}
    </BarChart>
  );
}

/** The name of a group on the left, whole: on several lines when it is long. */
function Name({ x = 0, y = 0, payload, letters }: { x?: number; y?: number; payload?: { value: string }; letters: number }) {
  const lines = wrap(payload?.value ?? "", letters);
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

export const Swatch = ({ color, pale }: { color: Color; pale?: boolean }) => (
  <span data-swatch className="inline-block h-2.5 w-2.5 shrink-0 rounded-sm" style={{ backgroundColor: shadeOf(color, pale) }} />
);
