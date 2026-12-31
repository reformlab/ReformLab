// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** How the effects of a run, and their range, are read and written on screen. */

import type { AboutRun, EffectsResponse, PaidColumn, Payments, Policy, SensitivityResponse } from "@/api/types";
import { say, t, textsOf } from "@/language";
import type { Tenths } from "@/language/en";
import { formatCurrency, formatPercent, formatRate, formatTotal } from "@/utils/formatters";
import { FUELS, fuelsOf, fuelsText, kindsOf, listText, pointText } from "@/utils/policies";

export type Range = [low: number, high: number];
/** The cost is the budget seen from the other side. */
export type RangeColumn = "revenue" | "spending" | PaidColumn | "budget" | "cost" | "entitled_households" | `mean_effect_d${number}`;

/** What several runs of the same kind say together: the policies of all of them, and what these replace in the law. */
export function together(runs: AboutRun[]): AboutRun {
  const once = (names: "policy_names" | "law_names") =>
    [...new Map(runs.flatMap((run) => run[names]).map((name) => [say(name), name])).values()];
  return {
    ...runs[0],
    policy_types: [...new Set(runs.flatMap((run) => run.policy_types))],
    policy_names: once("policy_names"),
    law_names: once("law_names"),
    // A run without a carbon tax has no rate: the tax in force is the same for all
    current_law_rate: runs.find((run) => run.current_law_rate !== null)?.current_law_rate ?? null,
  };
}

/** The words for the effects of one or several runs. Those of a carbon tax are only for runs that have one. */
export function wordsOf({ unit, compared_with, policy_types }: AboutRun): typeof t.effects {
  const words = textsOf(unit).effects;
  if (compared_with === "tax_law") return { ...words, ...t.taxReform.effects };
  const { tax, onlyTax, voucher } = kindsOf(policy_types);
  return {
    ...words,
    ...(onlyTax ? {} : t.otherPolicies.beside),
    ...(tax ? {} : t.otherPolicies.alone),
    ...(voucher && !tax ? { taxByInput: t.voucher.byInput } : {}),
  };
}

/** What each type of policy pays to households, then all of them when several do. */
export function paymentsText(payments: Payments): { label: string; column: PaidColumn | "spending" }[] {
  const each = payments.map(({ column, name }) => ({ label: say(name), column }));
  return each.length > 1 ? [...each, { label: t.effects.paid, column: "spending" }] : each;
}

/**
 * What the effects start from, from the names of the policies and of what they replace in the law, then what is only
 * true of a carbon tax: its rate today, and the fuels that `policies` tax when it is not all of them. Without policies
 * (several runs), the text holds for any.
 */
export function startingPoint({ compared_with, current_law_rate, policy_types, policy_names, law_names }: AboutRun, policies: Policy[] = []): string {
  if (compared_with === "tax_law") return t.taxReform.start;
  const known = policies.length > 0;
  const { tax } = kindsOf(policy_types);
  const laws = listText(law_names.map(say));
  const [taxed, untaxed] = [fuelsText(fuelsOf(policies)), tax && known ? fuelsOf(policies, false) : []];
  const some = untaxed.length > 0;
  return (compared_with === "none"
    ? [t.effects.noneStart(pointText(compared_with, policy_names), laws), ...(some ? [t.effects.onlyTax(taxed)] : [])]
    : [
      t.effects.todayStart(laws),
      ...(!known && policy_types.length > 1 ? [t.effects.eachReplaces] : []),
      ...(tax
        ? [
          t.effects.taxToday(formatRate(current_law_rate ?? 0), fuelsText(FUELS)),
          ...(known ? [] : [t.effects.replacedEverywhere]),
          ...(some ? [t.effects.onlyTaxNow(taxed, fuelsText(untaxed))] : []),
          t.effects.laterRises,
        ]
        : []),
    ]).join(" ");
}

/** Whether there are ten groups, each within 10% of a tenth of the households. */
export function sameSize(households: number[]): boolean {
  const tenth = households.reduce((sum, n) => sum + n, 0) / 10;
  return households.length === 10 && households.every((n) => Math.abs(n - tenth) <= tenth / 10);
}

/** "+€78" or "-95 €". */
export function signed(value: number): string {
  const rounded = Math.round(value);
  return `${rounded > 0 ? "+" : ""}${formatCurrency(rounded === 0 ? 0 : rounded)}`;
}

/** "+€6.8 bn" or "-5,5 Md€". */
export function signedTotal(value: number): string {
  return `${value >= 0.5 ? "+" : ""}${formatTotal(value)}`;
}

/** 0.68 → "+0.68%" or "+0,68 %": a share given in %. */
export function signedShare(value: number): string {
  return `${value >= 0.005 ? "+" : ""}${formatPercent(value / 100, { decimals: 2 })}`;
}

/** Both ends in words, or null when they would print the same. The line can break between them, not after a sign. */
export function rangeText(range: Range | null, format: (value: number) => string): string | null {
  if (!range || format(range[0]) === format(range[1])) return null;
  return t.range(format(range[0]), format(range[1]), "\n");
}

interface Aid {
  payer: "state" | "energy_suppliers"; cost: number; lowest: number; highest: number; windfall: number; withdrawn: number;
}

/** What the policies change in the aid that each payer gives for what households choose, on one line of the effects. */
export function aidOf(data: EffectsResponse["data"], i: number): Aid[] {
  const paid = (["state", "energy_suppliers"] as const).map((payer) => {
    const of = payer === "state" ? "" : (`_${payer}` as const);
    const [cost, lowest, highest, windfall, withdrawn] = [
      data[`aid_cost${of}`], data[`aid_cost${of}_lowest`], data[`aid_cost${of}_highest`],
      data[`aid_windfall${of}`], data[`aid_withdrawn${of}`],
    ].map((amounts) => amounts?.[i] ?? 0);
    return { payer, cost, lowest, highest, windfall, withdrawn };
  });
  return paid.filter(({ cost, windfall, withdrawn }) => cost !== 0 || windfall !== 0 || withdrawn !== 0);
}

/** The value of each variant of the inputs, for one year. */
function byVariant(sensitivity: SensitivityResponse, column: RangeColumn, year: number): Map<string, number> {
  const { data } = sensitivity;
  // Without a policy that pays, the run has no column for it
  const value = (i: number) => (column === "cost" ? -data.budget[i] : (data[column] as (number | null)[] | undefined)?.[i] ?? 0);
  return new Map(data.variant.flatMap((variant, i) => (data.year[i] === year ? [[variant, value(i)] as const] : [])));
}

const ends = (values: number[]): Range | null => (values.length > 0 ? [Math.min(...values), Math.max(...values)] : null);

export function rangeOf(sensitivity: SensitivityResponse | null, column: RangeColumn, year: number): Range | null {
  if (!sensitivity) return null;
  // Without a tax among its policies, a run has no revenue, and without an aid no cost of it: this is not 0
  const amounts = column === "cost" ? [] : (sensitivity.data[column] as (number | null)[] | undefined);
  if (!amounts || amounts.includes(null)) return null;
  return ends([...byVariant(sensitivity, column, year).values()]);
}

/** The documented inputs that give each end of a range: several when they give the same amount. */
export function endsOf(sensitivity: SensitivityResponse, column: RangeColumn, year: number): [low: string, high: string] | null {
  const values = byVariant(sensitivity, column, year);
  const range = ends([...values.values()]);
  if (!range) return null;
  const { variant, label } = sensitivity.data;
  const inputs = (end: number) => variant.flatMap((name, i) =>
    (sensitivity.data.year[i] === year && values.get(name) === end ? [say(label[i])] : [])).join(t.or);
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
function tenthsOf(tenths: number[]): Tenths {
  const series: number[][] = [];
  for (const tenth of tenths) {
    const last = series[series.length - 1];
    if (last && last[last.length - 1] === tenth - 1) last.push(tenth);
    else series.push([tenth]);
  }
  const written = series.flatMap((one): (string | number)[] => (one.length > 2 ? [t.series(one[0], one[one.length - 1])] : one));
  return { text: listText(written), many: tenths.length > 1 };
}

/**
 * Who gains and who loses in a year, in one or two sentences, from the lowest tenth to the highest.
 * `budget` is what the State gains, or null when it is not known.
 */
export function whoPays(
  year: number,
  tenths: { group: number; effect: number; range: Range | null }[],
  budget: number | null,
  words = t.effects,
): string {
  const which = (test: (row: (typeof tenths)[number]) => boolean) => tenths.filter(test).map((row) => row.group);
  const gain = which((row) => Math.round(row.effect) > 0);
  const lose = which((row) => Math.round(row.effect) < 0);
  const unsure = which(({ range }) => range !== null && Math.round(range[0]) < 0 && Math.round(range[1]) > 0);

  let answer = words.noneChanges;
  if (gain.length === tenths.length) answer = words.allGain(budget !== null && budget < 0);
  else if (lose.length === tenths.length) answer = words.allLose(budget !== null && budget > 0);
  else if (gain.length > 0 && lose.length > 0) answer = words.loseAndGain(tenthsOf(lose), tenthsOf(gain));
  else if (lose.length > 0) answer = words.lose(tenthsOf(lose));
  else if (gain.length > 0) answer = words.gain(tenthsOf(gain));
  return words.whoPays(year, answer, unsure.length > 0 ? tenthsOf(unsure) : null);
}
