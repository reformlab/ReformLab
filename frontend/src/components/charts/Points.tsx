// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** One point per line of the table, by two amounts. Its area follows a third one. */

import { CartesianGrid, Dot, ReferenceLine, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis } from "recharts";

import { t } from "@/language";
import { brand } from "@/lib/brand-tokens";
import { Tip } from "./Groups";
import { AXIS, AXIS_TEXT, type ChartOf, marksOf, TIP_PLACE } from "./layout";
import { type Line, scaleOf } from "./table";

export function Points({ lines, panels, drawing, width }: ChartOf<"points">) {
  const { x, y, size, parts, equal, joined } = drawing;
  const everyone = panels.flat();
  // The line of equal amounts is only right when both axes hold the same amounts
  const amounts = (...keys: string[]) => everyone.flatMap((line) => keys.map((key) => line[key] as number));
  const across = scaleOf(amounts(x.key, ...(equal ? [y.key] : [])), x.text, width < 500 ? 3 : 5);
  const up = scaleOf(amounts(y.key, ...(equal ? [x.key] : [])), y.text);
  const weights = size ? everyone.map((line) => line[size.key] as number) : [1];
  const largest = weights.reduce((most, weight) => Math.max(most, weight), 0);
  // The largest first, so that they do not hide the others
  const ordered = size ? [...lines].sort((a, b) => (b[size.key] as number) - (a[size.key] as number)) : lines;
  const [first, last] = across.domain;

  return (
    <ScatterChart width={width} height={360} margin={{ top: 24, right: 24, bottom: 20, left: 0 }}>
      <CartesianGrid stroke={brand.slate200} syncWithTicks />
      <XAxis {...AXIS} {...across} type="number" interval={0} padding={{ right: 8 }} dataKey={x.key} tickFormatter={(tick: number) => x.text(tick)} label={{ value: x.name, position: "insideBottom", offset: -14, ...AXIS_TEXT }} />
      <YAxis {...AXIS} {...up} type="number" interval={0} padding={{ top: 8, bottom: 8 }} dataKey={y.key} tickFormatter={(tick: number) => y.text(tick)} width={64} label={{ value: y.name, position: "top", offset: 12, dx: -28, style: { textAnchor: "start" }, ...AXIS_TEXT }} />
      {size ? <ZAxis type="number" dataKey={size.key} domain={[0, largest]} range={[14, 260]} /> : <ZAxis range={[50, 50]} />}
      <ReferenceLine y={0} stroke={brand.slate500} />
      {equal ? <ReferenceLine segment={[{ x: first, y: first }, { x: last, y: last }]} stroke={brand.slate500} strokeDasharray="4 3" /> : null}
      <Tooltip
        {...TIP_PLACE}
        cursor={false}
        content={({ active, payload }) => {
          const line = (payload as { payload: Line }[] | undefined)?.[0]?.payload;
          if (!active || !line) return null;
          const [title, ...columns] = [...(parts ? [parts] : []), x, y, ...(size ? [size] : [])];
          return <Tip title={`${title.name}${t.colon}${title.text(line[title.key])}`} lines={columns.map(({ key, name, text }) => ({ name, text: text(line[key]) }))} />;
        }}
      />
      {marksOf(parts).map(({ name, color }, i) => (
        <Scatter
          key={name}
          name={name}
          data={parts ? ordered.filter((line) => line[parts.key] === parts.values[i].value) : ordered}
          fill={color.fill}
          fillOpacity={0.4}
          {...(joined ? { line: { stroke: color.fill, strokeWidth: 2 }, shape: <Dot r={2} fillOpacity={1} /> } : {})}
          isAnimationActive={false}
        />
      ))}
    </ScatterChart>
  );
}
