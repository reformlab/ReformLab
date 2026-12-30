// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** From the counts sent by the server (one line per pair of values) to one bar per value. */

import type { Labels, PopulationCrosstabResponse } from "@/api/types";
import { t } from "@/language";
import { labelOf } from "@/utils/population";

/** The group of the values without a name of their own. */
export const OTHER = "(other)";

export interface CrosstabBars {
  /** One entry per value of the first column, with the count of each group under the group's name. */
  bars: Record<string, string | number>[];
  groups: string[];
}

/** The groups with the most rows keep their name, up to `named`; the others are added together. `values` are the words of the population. */
export function toBars(
  { col_a, col_b, data }: PopulationCrosstabResponse, named: number, values: Record<string, Labels> = {},
): CrosstabBars {
  const text = (value: unknown, column: string) =>
    (value === null || value === undefined ? t.profile.missing : labelOf(values[column], value));
  const count = (row: Record<string, unknown>) => Number(row[`${col_a}_count`]);

  const totals = new Map<string, number>();
  for (const row of data) totals.set(text(row[col_b], col_b), (totals.get(text(row[col_b], col_b)) ?? 0) + count(row));
  const ranked = [...totals.keys()].sort((a, b) => totals.get(b)! - totals.get(a)!);
  const kept = ranked.slice(0, named);

  const bars = new Map<string, Record<string, string | number>>();
  for (const row of data) {
    const value = text(row[col_a], col_a);
    const name = text(row[col_b], col_b);
    const group = kept.includes(name) ? name : OTHER;
    const bar = bars.get(value) ?? { value };
    bar[`n:${group}`] = Number(bar[`n:${group}`] ?? 0) + count(row);
    bars.set(value, bar);
  }
  return { bars: [...bars.values()], groups: ranked.length > named ? [...kept, OTHER] : kept };
}
