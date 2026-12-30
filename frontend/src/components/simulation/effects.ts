// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** How the effects of a run, and their range, are read and written on screen. */

import type { ComparisonPoint, EffectsResponse, Policy, SensitivityResponse, TenthsBy } from "@/api/types";
import { formatCurrency, formatExact, formatNumber } from "@/utils/formatters";
import { FUELS, fuelsOf, fuelsText, listText } from "@/utils/policies";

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

/** What the effects start from, what this leaves out, and the fuels that `policies` tax when it is not all of them. */
export function startingPoint({ compared_with, current_law_rate }: EffectsResponse["metadata"], policies?: Policy[]): string {
  const untaxed = policies ? fuelsOf(policies, false) : [];
  const only = policies && untaxed.length > 0 ? ` The policies only tax ${fuelsText(fuelsOf(policies))}` : "";
  if (compared_with === "no_carbon_tax") {
    return "Compared with no carbon tax at all, not with today's law: French fuel prices already include a carbon tax." +
      (only && `${only}.`);
  }
  return (
    `Compared with today's law, counted as a carbon tax of €${formatExact(current_law_rate ?? 0)} per tonne on ` +
    `${fuelsText(Object.keys(FUELS))}, without dividend, in every year simulated. The policies replace this tax` +
    `${policies ? "" : ", also on the fuels that they leave out"}.` +
    (only && `${only}: there is no longer any tax on ${fuelsText(untaxed)}.`) +
    " Later rises of the excise on heating fuels are not counted."
  );
}

export const UNEVEN_TENTHS =
  "The ten groups do not hold a tenth of the households each: this population has few rows, or many equal incomes.";

/** Whether there are ten groups, each within 10% of a tenth of the households. */
export function sameSize(households: number[]): boolean {
  const tenth = households.reduce((sum, n) => sum + n, 0) / 10;
  return households.length === 10 && households.every((n) => Math.abs(n - tenth) <= tenth / 10);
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

/** Both ends in words, or null when they would print the same. The line can break between them, not after a sign. */
export function rangeText(range: Range | null, format: (value: number) => string): string | null {
  if (!range || format(range[0]) === format(range[1])) return null;
  return `from ${format(range[0])}\nto ${format(range[1])}`;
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

/** The documented inputs that give each end of a range: several when they give the same amount. */
export function endsOf(sensitivity: SensitivityResponse, column: RangeColumn, year: number): [low: string, high: string] | null {
  const values = byVariant(sensitivity, column, year);
  const range = ends([...values.values()]);
  if (!range) return null;
  const { variant, label } = sensitivity.data;
  const inputs = (end: number) => variant.flatMap((name, i) =>
    (sensitivity.data.year[i] === year && values.get(name) === end ? [label[i]] : [])).join("; or ");
  return [inputs(range[0]), inputs(range[1])];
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

/** "1 to 4", or "1, 2 and 10". */
function tenthsText(tenths: number[]): string {
  const series: number[][] = [];
  for (const tenth of tenths) {
    const last = series[series.length - 1];
    if (last && last[last.length - 1] === tenth - 1) last.push(tenth);
    else series.push([tenth]);
  }
  return listText(series.flatMap((one): (string | number)[] => (one.length > 2 ? [`${one[0]} to ${one[one.length - 1]}`] : one)));
}

/**
 * Who gains and who loses in a year, in one or two sentences, from the lowest tenth to the highest.
 * `budget` is what the State gains, or null when it is not known.
 */
export function whoPays(
  year: number,
  tenths: { group: string; effect: number; range: Range | null }[],
  budget: number | null,
): string {
  const which = (test: (row: (typeof tenths)[number]) => boolean) => tenths.filter(test).map((row) => Number(row.group));
  const named = (some: number[], one: string, many: string) =>
    `${some.length === 1 ? "tenth" : "tenths"} ${tenthsText(some)} ${some.length === 1 ? one : many}`;
  const gain = which((row) => Math.round(row.effect) > 0);
  const lose = which((row) => Math.round(row.effect) < 0);
  const unsure = which(({ range }) => range !== null && Math.round(range[0]) < 0 && Math.round(range[1]) > 0);

  let answer = "no tenth of households gains or loses income";
  if (gain.length === tenths.length) {
    answer = `every tenth of households gains income${budget !== null && budget < 0 ? ": the State pays, as it gives up or pays back what today's tax brings in" : ""}`;
  } else if (lose.length === tenths.length) {
    answer = `every tenth of households loses income${budget !== null && budget > 0 ? ": the State receives it" : ""}`;
  } else if (gain.length + lose.length > 0) {
    answer = [
      ...(lose.length > 0 ? [`${named(lose, "loses", "lose")} income`] : []),
      ...(gain.length > 0 ? [`${named(gain, "gains", "gain")} ${lose.length > 0 ? "some" : "income"}`] : []),
    ].join(" and ");
  }
  return `On average in ${year}, ${answer}.` +
    (unsure.length > 0 ? ` But ${named(unsure, "can gain or lose", "can gain or lose")}, depending on the inputs tested.` : "");
}
