// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Bars: alone, side by side, on each other, or both. */

import { Bar, Cell, ErrorBar, LabelList } from "recharts";

import { t } from "@/language";
import { brand } from "@/lib/brand-tokens";
import { Groups, groupsOf, type Layout, PALE, partsOf, Tip, usePlace } from "./Groups";
import { COLORS, type DrawingOf, GAIN, type Line, LOSS } from "./table";

/** One bar of each group, or a piece of one. */
interface Series {
  key: string;
  name: string;
  color: (typeof COLORS)[number];
  pale?: boolean;
  stack: string;
  amount: (lines: Line[]) => number | null;
  range: (lines: Line[]) => [number, number] | null;
}

type Row = { name: string } & Record<string, number | string | null | [number, number]>;

const LABEL = { fontSize: 11, className: "tabular-nums" } as const;
const wide = (text: string) => text.length * 6.2;

export function Bars({ lines, all, drawing, width }: { lines: Line[]; all: Line[]; drawing: DrawingOf<"bars">; width: number }) {
  const { by, values, parts, stacked, bySign, range: ends } = drawing;
  const text = values[0].text;
  const series = values.flatMap((measure, i) => partsOf(parts).map((part): Series => {
    const key = `${measure.key}:${part.name}`;
    const number = (group: Line[], column: string) => (part.of(group)?.[column] ?? null) as number | null;
    return {
      key,
      name: [...(values.length > 1 ? [measure.name] : []), ...(parts ? [part.name] : [])].join(", ") || measure.name,
      color: parts ? part.color : measure.color ?? COLORS[i],
      pale: parts && measure.pale,
      stack: stacked === "parts" ? measure.key : stacked === "values" ? part.name || "all" : key,
      amount: (group) => number(group, measure.key),
      range: (group) => {
        const [low, high] = ends?.map((end) => number(group, end)) ?? [];
        return low == null || high == null ? null : [low, high];
      },
    };
  }));
  const stacks = [...new Set(series.map(({ stack }) => stack))];
  const totalOf = (group: Line[], stack: string) =>
    series.filter((one) => one.stack === stack).reduce((sum, one) => sum + (one.amount(group) ?? 0), 0);

  const rows = groupsOf(lines, by).map(({ name, lines: group }) => {
    const row: Row = { name };
    for (const one of series) {
      const [amount, range] = [one.amount(group), one.range(group)];
      row[one.key] = stacked ? amount ?? 0 : amount;
      row[`${one.key} range`] = range && amount !== null ? [amount - range[0], range[1] - amount] : null;
    }
    for (const stack of stacks) row[`${stack} total`] = totalOf(group, stack);
    return row;
  });
  // Several charts with the same scale: the amounts of all of them
  const amounts = groupsOf(all, by).flatMap(({ lines: group }) => {
    const panels = all === lines ? [group] : split(group, lines.length === 0 ? null : lines[0]);
    return panels.flatMap((some) => stacks.map((stack) => totalOf(some, stack)).concat(series.flatMap((one) => one.range(some) ?? [])));
  });
  // The total of a bar is worth writing only when it changes from one to another
  const totals = rows.flatMap((row) => stacks.map((stack) => text(row[`${stack} total`] as number)));
  const written = new Set(totals).size > 1;

  return (
    <Groups
      rows={rows}
      amounts={amounts}
      text={text}
      beside={stacks.length}
      thickest={stacked ? 44 : 24}
      width={width}
      tip={(row) => (
        <Tip
          title={`${by.name}${t.colon}${row.name}`}
          lines={series.map(({ key, name, color, pale }) => {
            const range = row[`${key} range`] as [number, number] | null;
            const amount = row[key] as number | null;
            return {
              name,
              text: amount === null ? "—" : `${text(amount)}${range ? ` (${t.to(text(amount - range[0]), text(amount + range[1]))})` : ""}`,
              color: bySign ? (amount !== null && amount < 0 ? LOSS : GAIN) : color,
              pale,
            };
          })}
        />
      )}
    >
      {(layout) => series.map((one) => {
        const last = series.filter(({ stack }) => stack === one.stack).at(-1) === one;
        return (
          <Bar
            key={one.key}
            dataKey={one.key}
            fill={one.color.fill}
            fillOpacity={one.pale ? PALE : 1}
            barSize={layout.thickness}
            isAnimationActive={false}
            {...(stacked ? { stackId: one.stack, stroke: "white" } : { radius: layout.lying ? [0, 4, 4, 0] : [4, 4, 0, 0] })}
          >
            {bySign ? rows.map((row) => <Cell key={row.name} fill={((row[one.key] as number | null) ?? 0) < 0 ? LOSS.fill : GAIN.fill} />) : null}
            {ends ? <ErrorBar dataKey={`${one.key} range`} width={5} strokeWidth={1.5} stroke={brand.slate800} isAnimationActive={false} /> : null}
            {stacked ? <LabelList content={<Inside text={text} ink={one.pale ? "#0f172a" : one.color.ink} />} /> : null}
            {!stacked || (last && written) ? (
              <LabelList
                content={<AtTheEnd layout={layout} at={(i) => {
                  const amount = rows[i]?.[stacked ? `${one.stack} total` : one.key] as number | null;
                  const range = rows[i]?.[`${one.key} range`] as [number, number] | null;
                  if (amount === null || amount === undefined) return null;
                  return { end: amount < 0 ? amount - (range?.[0] ?? 0) : amount + (range?.[1] ?? 0), text: text(amount) };
                }} />}
              />
            ) : null}
          </Bar>
        );
      })}
    </Groups>
  );
}

interface LabelProps { x?: number; y?: number; width?: number; height?: number; index?: number; value?: number }

/** A figure on a piece of a bar, if the piece is large enough. */
function Inside({ x = 0, y = 0, width = 0, height = 0, value, text, ink }: LabelProps & { text: (value: number) => string; ink: string }) {
  const written = text(Number(value));
  if (Math.abs(width) < wide(written) || Math.abs(height) < 13) return null;
  return <text x={x + width / 2} y={y + height / 2} dy="0.35em" textAnchor="middle" fill={ink} {...LABEL}>{written}</text>;
}

/** A figure at the end of a bar, beyond its range, if it does not touch the next one. */
function AtTheEnd({ x = 0, y = 0, width = 0, height = 0, index = 0, layout, at }: LabelProps & {
  layout: Layout;
  at: (index: number) => { end: number; text: string } | null;
}) {
  const place = usePlace(layout.lying);
  const label = at(index);
  if (!place || !label || layout.room < wide(label.text) + 4) return null;
  const side = label.end < 0 ? -1 : 1;
  const end = place(label.end);
  return layout.lying
    ? <text x={end + side * 5} y={y + height / 2} dy="0.35em" textAnchor={side < 0 ? "end" : "start"} fill={brand.slate800} {...LABEL}>{label.text}</text>
    : <text x={x + width / 2} y={end - side * 5} dy={side < 0 ? "0.7em" : 0} textAnchor="middle" fill={brand.slate800} {...LABEL}>{label.text}</text>;
}
