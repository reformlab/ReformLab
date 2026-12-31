// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The counts of two columns crossed, as the server sends them (one line per pair of values), with few enough groups for a chart. */

import type { PopulationCrosstabResponse } from "@/api/types";
import { type Line, valuesOf } from "@/components/charts/table";

/** The group of the values without a colour of their own. */
export const OTHER = "(other)";

/** One line per value and group. The groups with the most rows come first, up to `named`; the others are added together. */
export function crossed({ col_a, col_b, data }: PopulationCrosstabResponse, named: number): Line[] {
  const pairs = data.map((row) => ({
    value: (row[col_a] ?? null) as Line[string], group: (row[col_b] ?? null) as Line[string], count: Number(row[`${col_a}_count`]),
  }));
  const total = (lines: Line[]) => lines.reduce((sum, line) => sum + Number(line.count), 0);
  const ranked = valuesOf(pairs, "group")
    .map((group) => ({ group, count: total(pairs.filter((pair) => pair.group === group)) }))
    .sort((a, b) => b.count - a.count)
    .map(({ group }) => group);
  const kept = ranked.slice(0, ranked.length > named ? named - 1 : named);

  return valuesOf(pairs, "value").flatMap((value) => {
    const same = pairs.filter((pair) => pair.value === value);
    const others = same.filter(({ group }) => !kept.includes(group));
    return [
      ...kept.flatMap((group) => same.filter((pair) => pair.group === group)),
      ...(others.length > 0 ? [{ value, group: OTHER, count: total(others) }] : []),
    ];
  });
}
