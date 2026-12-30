// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** How the effects of a run, and their range, are read and written on screen. */

import { ApiError } from "@/api/client";
import type { ComparisonPoint, EffectsResponse, SensitivityResponse, TenthsBy } from "@/api/types";
import { formatCurrency, formatNumber } from "@/utils/formatters";

export type Range = [low: number, high: number];
export type RangeColumn = "revenue" | "budget" | `mean_effect_d${number}`;

export const COMPARISON_POINTS: Record<ComparisonPoint, string> = {
  current_law: "today's law",
  no_carbon_tax: "no carbon tax",
};

/** What the first tenth has the least of, and the last one the most, and why. */
export const TENTHS_BY: Record<TenthsBy, { what: string; note: string }> = {
  standard_of_living: {
    what: "standard of living",
    note: "Standard of living is the income divided by the consumption units of the household, so that large and small households can be compared.",
  },
  income: {
    what: "incomes",
    note: "Households are sorted by income whatever their size: this population does not give their consumption units.",
  },
};

/** What the effects of a run start from, and what this leaves out. */
export function startingPoint({ compared_with, current_law_rate }: EffectsResponse["metadata"]): string {
  if (compared_with === "no_carbon_tax") {
    return "Compared with no carbon tax at all, not with today's law: French fuel prices already include a carbon tax.";
  }
  return (
    `Compared with today's law, counted as a carbon tax of €${current_law_rate} per tonne on motor fuels, heating oil ` +
    "and gas, without dividend, in every year simulated. The policy replaces this tax: what it does not cover is no " +
    "longer taxed, and paying all its revenue back also pays back what the tax brings in today. Later rises of the excise on heating fuels are not counted."
  );
}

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
  return formatCurrency(Math.abs(value) < 0.5 ? 0 : value);
}

/** "+€6.8 bn" or "-€5.5 bn". */
export function signedMoney(value: number): string {
  return `${value >= 0.5 ? "+" : ""}${money(value)}`;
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
  const after = byVariant(run, column, year);
  const before = byVariant(reference, column, year);
  // An input that only one of the runs uses, such as what car buyers react to, leaves the other as it is
  const differences = [...new Set([...after.keys(), ...before.keys()])].flatMap((variant) => {
    const value = after.get(variant) ?? after.get("central");
    const other = before.get(variant) ?? before.get("central");
    return value === undefined || other === undefined ? [] : [value - other];
  });
  return ends(differences);
}
