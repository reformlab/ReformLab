// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** From the counts sent by the server (one line per pair of values) to one bar per value. */

import type { PopulationCrosstabResponse } from "@/api/types";

export const OTHER = "All other values";

export interface CrosstabBars {
  /** One entry per value of the first column, with the count of each group under the group's name. */
  bars: Record<string, string | number>[];
  groups: string[];
}

/** The groups with the most rows keep their name, up to `named`; the others are added together. */
export function toBars({ col_a, col_b, data }: PopulationCrosstabResponse, named: number): CrosstabBars {
  const text = (value: unknown) => (value === null || value === undefined ? "(missing)" : String(value));
  const count = (row: Record<string, unknown>) => Number(row[`${col_a}_count`]);

  const totals = new Map<string, number>();
  for (const row of data) totals.set(text(row[col_b]), (totals.get(text(row[col_b])) ?? 0) + count(row));
  const ranked = [...totals.keys()].sort((a, b) => totals.get(b)! - totals.get(a)!);
  const kept = ranked.slice(0, named);

  const bars = new Map<string, Record<string, string | number>>();
  for (const row of data) {
    const value = text(row[col_a]);
    const group = kept.includes(text(row[col_b])) ? text(row[col_b]) : OTHER;
    const bar = bars.get(value) ?? { value };
    bar[`n:${group}`] = Number(bar[`n:${group}`] ?? 0) + count(row);
    bars.set(value, bar);
  }
  return { bars: [...bars.values()], groups: ranked.length > named ? [...kept, OTHER] : kept };
}
