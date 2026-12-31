// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Bars: alone, side by side, on each other, or both. */

import { Bar, Cell, LabelList } from "recharts";

import { t } from "@/language";
import { brand } from "@/lib/brand-tokens";
import { Groups, Tip } from "./Groups";
import { type ChartOf, groupsOf, LANE, type Layout, marksOf, shadeOf, usePlace, widthOf } from "./layout";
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
  beside: (lines: Line[]) => string;
}

type Row = { name: string } & Record<string, number | string | null | [number, number]>;

const LABEL = { fontSize: 11, className: "tabular-nums" } as const;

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
        // Ends that are written alike say nothing, and their line would be read as a minus sign
        return low == null || high == null || measure.text(low) === measure.text(high) ? null : [low, high];
      },
      beside: (group) => (measure.beside && part.of(group) ? ` (${measure.beside.text(part.of(group)![measure.beside.key])})` : ""),
    };
  });
  const stacks = [...new Set(series.map(({ stack }) => stack))];
  const totalOf = (group: Line[], stack: string) =>
    series.filter((one) => one.stack === stack).reduce((sum, one) => sum + (one.amount(group) ?? 0), 0);

  const rows = groupsOf(lines, by).map(({ name, lines: group }) => {
    const row: Row = { name, tone: tones?.of(group[0]).fill ?? null };
    for (const one of series) {
      const amount = one.amount(group);
      row[one.key] = stacked ? amount ?? 0 : amount;
      row[`${one.key} range`] = one.range(group);
      row[`${one.key} beside`] = one.beside(group);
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
  // What stands at the end of the bars
  const texts = stacked ? (written ? totals : []) : rows.flatMap((row) => series.map((one) => one.text(row[one.key] as number | null)));

  return (
    <Groups
      rows={rows}
      amounts={amounts}
      tick={values[0].tick ?? values[0].text}
      label={Math.max(0, ...texts.map(widthOf))}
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
              text: amount === null ? "—" : `${text(amount)}${range ? ` (${t.to(text(range[0]), text(range[1]))})` : ""}${row[`${key} beside`] as string}`,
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
            {pieces ? <LabelList content={<Inside at={(i) => {
              // The library can ask for a row of the lines before
              const amount = rows[i]?.[one.key] as number | undefined;
              return amount === undefined || (amount === rows[i][`${one.stack} total`] && written) ? "" : one.text(amount);
            }} ink={one.pale ? "#0f172a" : one.color.ink} />} /> : null}
            {!stacked || (last && written) ? (
              <LabelList
                content={<AtTheEnd layout={layout} at={(i) => {
                  const amount = rows[i]?.[stacked ? `${one.stack} total` : one.key] as number | null | undefined;
                  return amount == null ? null : { amount, text: one.text(amount), range: stacked ? null : rows[i][`${one.key} range`] as [number, number] | null };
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
  if (Math.abs(width) < widthOf(written) || Math.abs(height) < 13) return null;
  return <text x={x + width / 2} y={y + height / 2} dy="0.35em" textAnchor="middle" fill={ink} {...LABEL}>{written}</text>;
}

/** A figure at the end of a bar. A range, when there is one, is a line along an edge of the bar: both are read. */
function AtTheEnd({ x = 0, y = 0, width = 0, height = 0, index = 0, layout, at }: LabelProps & {
  layout: Layout;
  at: (index: number) => { amount: number; text: string; range: [number, number] | null } | null;
}) {
  const place = usePlace(layout);
  const one = at(index);
  if (!place || !one) return null;
  const { amount, text, range } = one;
  const { lying } = layout;
  const beyond = place(amount) + (lying === (amount < 0) ? -5 : 5);
  const lane = range ? LANE[lying ? "lying" : "upright"] : 0;
  // Without a figure beside it, the range is in the middle
  const middle = layout.labels ? lane / 2 : width / 2;
  const words = lying
    ? { x: beyond, y: y + (height - lane) / 2, dy: "0.35em", textAnchor: amount < 0 ? "end" as const : "start" as const }
    : { x: range ? x + lane : x + width / 2, y: beyond, dy: amount < 0 ? "0.7em" : 0, textAnchor: range ? "start" as const : "middle" as const };
  return (
    <>
      {range ? <Range ends={[place(range[0]), place(range[1])]} at={lying ? y + height - lane / 2 : x + middle} lying={lying} /> : null}
      {layout.labels ? <text {...words} fill={brand.slate800} {...LABEL}>{text}</text> : null}
    </>
  );
}

/** A line between both ends, each with a mark across it. */
function Range({ ends: [low, high], at, lying }: { ends: [number, number]; at: number; lying: boolean }) {
  const line = (from: [number, number], to: [number, number]) =>
    (lying ? `M${from[0]} ${from[1]}L${to[0]} ${to[1]}` : `M${from[1]} ${from[0]}L${to[1]} ${to[0]}`);
  const marks = [low, high].map((end) => line([end, at - 3], [end, at + 3])).join("");
  return <path data-range d={line([low, at], [high, at]) + marks} fill="none" stroke={brand.slate800} strokeWidth={1.5} />;
}
