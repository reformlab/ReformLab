// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * What bars and boxes share: one group after the other along an axis, amounts along the other, zero always there.
 * Groups stand side by side when their names fit under them, and one under the other when they do not, as on a phone.
 */

import type { ReactNode } from "react";
import { BarChart, CartesianGrid, ReferenceLine, Tooltip, XAxis, YAxis } from "recharts";

import { brand } from "@/lib/brand-tokens";
import { AXIS, AXIS_TEXT, DIGIT, HEIGHT, type Layout, LETTER, padding, shadeOf, TIP_PLACE } from "./layout";
import { type Color, scaleOf, wrap } from "./table";

interface GroupsProps<Row extends { name: string }> {
  rows: Row[];
  /** Every amount that the scale must hold. */
  amounts: number[];
  tick: (value: number) => string;
  /** The longest text at the end of a bar, in letters. */
  letters?: number;
  /** Whether some bars have a range: their figure stands next to them, not on it. */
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
  rows, amounts, tick, letters = 0, ranged = false, beside, thickest, width, tip, children, following = false, withoutZero, ...options
}: GroupsProps<Row>) {
  const widestOf = (marks: number[]) => Math.max(...marks.map((mark) => tick(mark).length)) * DIGIT;
  let { domain, ticks } = scaleOf(amounts, width < 500 ? 4 : 5, withoutZero);
  const widest = widestOf(ticks);
  const longest = Math.max(0, ...rows.map(({ name }) => name.length)) * LETTER;
  const slot = (width - widest - 24) / Math.max(1, rows.length);
  const lying = options.lying === true || (!following && (longest + 6 > slot || slot / beside < 9));
  // Several bars side by side are as wide as their figures, if there is room for them
  const each = Math.floor((slot * 0.86) / beside) - 2;
  // Figures are a little smaller than the texts of the axes
  const label = letters * LETTER * 0.9;
  const thickness = lying ? (beside > 1 ? 13 : 18) : Math.min(beside > 1 && each >= label ? Math.max(thickest, label) : thickest, each);
  const names = Math.min(longest + 10, width * 0.4);
  const aside = ranged && !lying && beside === 1 && slot - thickness >= label + 6;
  // Amounts written from left to right need room for each
  if (lying) ({ domain, ticks } = scaleOf(amounts, Math.min(5, Math.max(1, Math.floor((width - names - 100) / (widest + 12)))), withoutZero));

  const amount = {
    ...AXIS, type: "number" as const, domain, ticks,
    interval: 0 as const, tickFormatter: tick, padding: padding(domain, lying),
  };
  const group = { ...AXIS, type: "category" as const, dataKey: "name", interval: 0 as const };
  return (
    <BarChart
      data={rows}
      width={width}
      height={lying ? rows.length * (beside * (thickness + 2) + 10) + 40 : HEIGHT}
      layout={lying ? "vertical" : "horizontal"}
      margin={{ top: 4, right: lying ? 12 : aside ? Math.max(4, label + 8 - (slot - thickness) / 2) : 4, bottom: 0, left: 0 }}
      barGap={2}
      barCategoryGap={0}
    >
      <CartesianGrid stroke={brand.slate200} vertical={lying} horizontal={!lying} syncWithTicks />
      {lying ? <XAxis {...amount} height={24} /> : <XAxis {...group} height={24} interval={following ? "preserveStartEnd" : 0} />}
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
      {children({
        lying,
        thickness,
        labels: lying || (beside > 1 ? each >= label : slot >= label),
        aside,
      })}
    </BarChart>
  );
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

export const Swatch = ({ color, pale }: { color: Color; pale?: boolean }) => (
  <span data-swatch className="inline-block h-2.5 w-2.5 shrink-0 rounded-sm" style={{ backgroundColor: shadeOf(color, pale) }} />
);
