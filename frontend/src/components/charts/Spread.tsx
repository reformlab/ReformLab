// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Boxes: a line for 80% of the households of a group, a box for the middle half, a mark for the median. */

import { Bar } from "recharts";

import { t } from "@/language";
import { Groups, Tip } from "./Groups";
import { type ChartOf, groupsOf, marksOf } from "./layout";
import type { Line } from "./table";

type Row = { name: string } & Record<string, number[] | string | undefined>;

export function Spread({ lines, panels, drawing, width }: ChartOf<"spread">) {
  const { by, quantiles, parts, lying, withoutZero } = drawing;
  const series = marksOf(parts);
  const read = (line: Line | undefined) => line && quantiles.map(({ key }) => line[key] as number);
  const rows = groupsOf(lines, by).map(({ name, lines: group }): Row => ({
    name, ...Object.fromEntries(series.map((one) => [`:${one.name}`, read(one.of(group))])),
  }));
  const { text } = quantiles[0];

  return (
    <Groups
      rows={rows}
      amounts={panels.flat().flatMap((line) => read(line) ?? [])}
      tick={text}
      lying={lying}
      withoutZero={withoutZero}
      beside={series.length}
      thickest={24}
      width={width}
      tip={(row) => (
        <Tip
          title={`${by.name}${t.colon}${row.name}`}
          lines={series.flatMap(({ name, color }) => {
            const amounts = row[`:${name}`] as number[] | undefined;
            const figures = amounts ? quantiles.map((quantile, i) => ({ name: quantile.name, text: text(amounts[i]) })) : [];
            return [...(parts ? [{ name, text: amounts ? "" : "—", color }] : []), ...figures];
          })}
        />
      )}
    >
      {(layout) => series.map(({ name, color }) => (
        <Bar
          key={name}
          name={name}
          dataKey={(row: Row) => {
            const amounts = row[`:${name}`] as number[] | undefined;
            return amounts && [amounts[0], amounts[4]];
          }}
          barSize={layout.thickness}
          isAnimationActive={false}
          shape={(shape: unknown) => {
            const { payload, ...place } = shape as Place & { payload: Row };
            return <Box {...place} lying={layout.lying} fill={color.fill} amounts={payload[`:${name}`] as number[]} />;
          }}
        />
      ))}
    </Groups>
  );
}

interface Place { x: number; y: number; width: number; height: number }

/** The bar goes from the first amount to the last one: the others are in proportion between its ends. */
function Box({ x, y, width, height, lying, fill, amounts }: Place & { lying: boolean; fill: string; amounts: number[] }) {
  const [first, low, , high, last] = amounts;
  const share = (amount: number) => (last > first ? (amount - first) / (last - first) : 0);
  const along = (amount: number) => (lying ? x + share(amount) * width : y + Math.abs(height) - share(amount) * Math.abs(height));
  const across = lying ? y + height / 2 : x + width / 2;
  const half = (lying ? height : width) / 2;
  const line = (from: number, to: number, size: number, more: object) => (lying
    ? <line x1={along(from)} x2={along(to)} y1={across - size} y2={across + size} {...more} />
    : <line y1={along(from)} y2={along(to)} x1={across - size} x2={across + size} {...more} />);
  const box = { from: Math.min(along(low), along(high)), size: Math.max(2, Math.abs(along(high) - along(low))) };
  return (
    <g>
      {line(first, last, 0, { stroke: fill, strokeWidth: 2 })}
      {line(first, first, half / 2, { stroke: fill, strokeWidth: 2 })}
      {line(last, last, half / 2, { stroke: fill, strokeWidth: 2 })}
      <rect
        {...(lying
          ? { x: box.from, width: box.size, y: across - half, height: 2 * half }
          : { y: box.from, height: box.size, x: across - half, width: 2 * half })}
        rx={2}
        fill="white"
        stroke={fill}
        strokeWidth={1.5}
      />
      {line(amounts[2], amounts[2], half, { stroke: fill, strokeWidth: 4 })}
    </g>
  );
}
