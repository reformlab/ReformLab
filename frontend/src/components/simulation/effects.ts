// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** How the effects of a run, and their range, are read and written on screen. */

import { ApiError } from "@/api/client";
import type { SensitivityResponse } from "@/api/types";
import { formatCurrency, formatNumber } from "@/utils/formatters";

export type Range = [low: number, high: number];
export type RangeColumn = "revenue" | `mean_effect_d${number}`;

/** Rates: ministry of ecology, "Guide 2026 sur la fiscalité des énergies", pages 8 and 9. */
export const STARTING_POINT =
  "Compared with no carbon tax at all, not with today's law. French fuel prices already include a carbon tax, " +
  "€44.6 per tonne since 2018. To see what a reform would add, compare it with a run of a flat tax at that rate, " +
  "without dividend.";

export const UNEVEN_TENTHS =
  "The ten groups do not hold a tenth of the households each: this population has few rows, or many equal incomes.";

/** Whether there are ten groups, each within 10% of a tenth of the households. */
export function sameSize(households: number[]): boolean {
  const tenth = households.reduce((sum, n) => sum + n, 0) / 10;
  return households.length === 10 && households.every((n) => Math.abs(n - tenth) <= tenth / 10);
}

export function reasonOf(error: unknown): string {
  if (error instanceof ApiError) return error.why;
  return error instanceof Error ? error.message : String(error);
}

/** "+€78" or "-€95". */
export function signed(value: number): string {
  const rounded = Math.round(value);
  return `${rounded > 0 ? "+" : ""}${formatCurrency(rounded === 0 ? 0 : rounded)}`;
}

export function money(value: number): string {
  if (Math.abs(value) >= 1e9) return `${value < 0 ? "-" : ""}€${formatNumber(Math.abs(value) / 1e9, { decimals: 1 })} bn`;
  if (Math.abs(value) >= 1e6) return `${value < 0 ? "-" : ""}€${formatNumber(Math.abs(value) / 1e6)} M`;
  return formatCurrency(value);
}

/** Both ends in words, or null when they would print the same. */
export function rangeText(range: Range | null, format: (value: number) => string): string | null {
  if (!range || format(range[0]) === format(range[1])) return null;
  return `from ${format(range[0])} to ${format(range[1])}`;
}

/** The value of each variant of the inputs, for one year. */
function byVariant(sensitivity: SensitivityResponse, column: RangeColumn, year: number): Map<string, number> {
  const { data } = sensitivity;
  return new Map(data.variant.flatMap((variant, i) => (data.year[i] === year ? [[variant, data[column][i]] as const] : [])));
}

const ends = (values: number[]): Range | null => (values.length > 0 ? [Math.min(...values), Math.max(...values)] : null);

export function rangeOf(sensitivity: SensitivityResponse | null, column: RangeColumn, year: number): Range | null {
  return sensitivity ? ends([...byVariant(sensitivity, column, year).values()]) : null;
}

/** Range of run minus reference. The same input changes in both runs, so what they share cancels out. */
export function rangeOfDifference(
  run: SensitivityResponse | null,
  reference: SensitivityResponse | null,
  column: RangeColumn,
  year: number,
): Range | null {
  if (!run || !reference || run.metadata.population_id !== reference.metadata.population_id) return null;
  const before = byVariant(reference, column, year);
  const differences = [...byVariant(run, column, year)].flatMap(([variant, value]) => {
    const other = before.get(variant);
    return other === undefined ? [] : [value - other];
  });
  return ends(differences);
}
