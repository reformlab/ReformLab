// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Bars: alone, side by side, on each other, or both. */

import { Bar, Cell, ErrorBar, LabelList } from "recharts";

import { t } from "@/language";
import { brand } from "@/lib/brand-tokens";
import { Groups, Tip } from "./Groups";
import { type ChartOf, groupsOf, type Layout, marksOf, shadeOf, usePlace } from "./layout";
import { type Color, type Column, COLORS, type Line } from "./table";

/** One bar of each group, or a piece of one. */
interface Series {
  key: string;
  name: string;
  text: Column["text"];
  color: Color;
  pale?: boolean;
  stack: string;
  amount: (lines: Line[]) => number | null;
  range: (lines: Line[]) => [number, number] | null;
}

type Row = { name: string } & Record<string, number | string | null | [number, number]>;

const LABEL = { fontSize: 11, className: "tabular-nums" } as const;
const wide = (text: string) => text.length * 6.6 + 3;

export function Bars({ lines, panels, drawing, width }: ChartOf<"bars">) {
  const { by, values, parts, stacked, tones, lying, following } = drawing;
  const both = values.flatMap((measure, i) => marksOf(parts).map((part) => ({ measure, part, i })));
  // Bars side by side: those of an option stand together. Bars on each other: those of a measure do
  const inOrder = stacked ? both : marksOf(parts).flatMap(({ name }) => both.filter(({ part }) => part.name === name));
  const series = inOrder.map(({ measure, part, i }): Series => {
    const key = `${measure.key}:${part.name}`;
    const number = (group: Line[], column: string) => (part.of(group)?.[column] ?? null) as number | null;
    return {
      key,
      name: [...(values.length > 1 ? [measure.name] : []), ...(parts ? [part.name] : [])].join(", ") || measure.name,
      text: measure.text,
      color: parts ? part.color : measure.color ?? COLORS[i],
      pale: parts && measure.pale,
      stack: stacked === "parts" ? measure.key : stacked === "values" ? part.name || "all" : key,
      amount: (group) => number(group, measure.key),
      range: (group) => {
        const [low, high] = measure.range?.map((end) => number(group, end.key)) ?? [];
        return low == null || high == null ? null : [low, high];
      },
    };
  });
  const stacks = [...new Set(series.map(({ stack }) => stack))];
  const totalOf = (group: Line[], stack: string) =>
    series.filter((one) => one.stack === stack).reduce((sum, one) => sum + (one.amount(group) ?? 0), 0);

  const rows = groupsOf(lines, by).map(({ name, lines: group }) => {
    const row: Row = { name, tone: tones?.of(group[0]).fill ?? null };
    for (const one of series) {
      const [amount, range] = [one.amount(group), one.range(group)];
      row[one.key] = stacked ? amount ?? 0 : amount;
      row[`${one.key} range`] = range && amount !== null ? [amount - range[0], range[1] - amount] : null;
    }
    for (const stack of stacks) row[`${stack} total`] = totalOf(group, stack);
    return row;
  });
  const amounts = panels.flatMap((panel) => groupsOf(panel, by)).flatMap(({ lines: group }) =>
    [...stacks.map((stack) => totalOf(group, stack)), ...series.flatMap((one) => one.range(group) ?? [])]);
  // The total of a bar is worth writing only when it changes from one to another
  const totals = rows.flatMap((row) => stacks.map((stack) => values[0].text(row[`${stack} total`] as number)));
  const written = new Set(totals).size > 1;
  const pieces = series.length > stacks.length;
  const texts = rows.flatMap((row) => (stacked ? [] : series.map((one) => one.text(row[one.key] as number | null))));

  return (
    <Groups
      rows={rows}
      amounts={amounts}
      tick={values[0].tick ?? values[0].text}
      letters={Math.max(0, ...texts.map(({ length }) => length))}
      ranged={series.some((one) => rows.some((row) => row[`${one.key} range`]))}
      lying={lying}
      following={following}
      beside={stacks.length}
      thickest={stacked ? 44 : 24}
      width={width}
      tip={(row) => (
        <Tip
          title={`${by.name}${t.colon}${row.name}`}
          lines={series.map(({ key, name, text, color, pale }) => {
            const range = row[`${key} range`] as [number, number] | null;
            const amount = row[key] as number | null;
            return {
              name,
              text: amount === null ? "—" : `${text(amount)}${range ? ` (${t.to(text(amount - range[0]), text(amount + range[1]))})` : ""}`,
              color: tones ? { ...color, fill: row.tone as string } : color,
              pale,
            };
          })}
        />
      )}
    >
      {(layout) => series.map((one) => {
        const round = Math.min(4, layout.thickness / 4);
        const last = series.filter(({ stack }) => stack === one.stack).at(-1) === one;
        return (
          <Bar
            key={one.key}
            dataKey={one.key}
            fill={shadeOf(one.color, one.pale)}
            barSize={layout.thickness}
            isAnimationActive={false}
            {...(stacked ? { stackId: one.stack, stroke: "white" } : { radius: layout.lying ? [0, round, round, 0] : [round, round, 0, 0] })}
          >
            {tones ? rows.map((row) => <Cell key={row.name} fill={row.tone as string} />) : null}
            {rows.some((row) => row[`${one.key} range`]) ? <ErrorBar dataKey={`${one.key} range`} width={5} strokeWidth={1.5} stroke={brand.slate800} isAnimationActive={false} /> : null}
            {pieces ? <LabelList content={<Inside at={(i) => (rows[i][one.key] === rows[i][`${one.stack} total`] && written ? "" : one.text(rows[i][one.key] as number))} ink={one.pale ? "#0f172a" : one.color.ink} />} /> : null}
            {!stacked || (last && written) ? (
              <LabelList
                content={<AtTheEnd layout={layout} at={(i) => {
                  const amount = rows[i]?.[stacked ? `${one.stack} total` : one.key] as number | null;
                  const range = rows[i]?.[`${one.key} range`] as [number, number] | null;
                  if (amount === null || amount === undefined) return null;
                  return { amount, end: amount < 0 ? amount - (range?.[0] ?? 0) : amount + (range?.[1] ?? 0), text: one.text(amount) };
                }} />}
              />
            ) : null}
          </Bar>
        );
      })}
    </Groups>
  );
}

interface LabelProps { x?: number; y?: number; width?: number; height?: number; index?: number }

/** A figure on a piece of a bar, if the piece is large enough. */
function Inside({ x = 0, y = 0, width = 0, height = 0, index = 0, at, ink }: LabelProps & { at: (index: number) => string; ink: string }) {
  const written = at(index);
  if (Math.abs(width) < wide(written) || Math.abs(height) < 13) return null;
  return <text x={x + width / 2} y={y + height / 2} dy="0.35em" textAnchor="middle" fill={ink} {...LABEL}>{written}</text>;
}

/** A figure at the end of a bar, or beyond its range when there is no room next to it. */
function AtTheEnd({ x = 0, y = 0, width = 0, height = 0, index = 0, layout, at }: LabelProps & {
  layout: Layout;
  at: (index: number) => { amount: number; end: number; text: string } | null;
}) {
  const place = usePlace(layout.lying);
  const label = at(index);
  if (!place || !label || !layout.labels) return null;
  const side = label.end < 0 ? -1 : 1;
  const end = place(label.end);
  const middle = x + width / 2;
  if (layout.aside && label.end !== label.amount) {
    // Not on the line of zero
    const [zero, level] = [place(0), place(label.amount)];
    const clear = label.amount < 0 ? Math.max(level, zero + 8) : Math.min(level, zero - 8);
    return <text x={middle + layout.thickness / 2 + 4} y={clear} dy="0.35em" fill={brand.slate800} {...LABEL}>{label.text}</text>;
  }
  return layout.lying
    ? <text x={end + side * 5} y={y + height / 2} dy="0.35em" textAnchor={side < 0 ? "end" : "start"} fill={brand.slate800} {...LABEL}>{label.text}</text>
    : <text x={middle} y={end - side * 5} dy={side < 0 ? "0.7em" : 0} textAnchor="middle" fill={brand.slate800} {...LABEL}>{label.text}</text>;
}
