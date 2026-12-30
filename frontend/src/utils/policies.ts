// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The policies of a scenario: made from a template, told in words, and as the server receives them. */

import type { Policy, PortfolioPolicyRequest, Template } from "@/api/types";
import { both, say, t } from "@/language";
import type { RunSettings } from "@/types/workspace";
import { formatExact, formatPercent, formatRate } from "@/utils/formatters";

export type Years = Pick<RunSettings, "startYear" | "endYear">;

/** What a carbon tax can apply to, as the server names it. */
export type Fuel = "transport_fuel" | "heating_fuel" | "natural_gas";
export const FUELS: readonly Fuel[] = ["transport_fuel", "heating_fuel", "natural_gas"];

const TENTHS = Array.from({ length: 10 }, (_, i) => `decile_${i + 1}`);

/** Whether the screen has the fields to change the policies of this type. */
export const hasForm = (type: string): boolean => type === "carbon_tax";

/** A new policy with the values of a template, and a name that no other policy of the scenario has. */
export function policyFromTemplate({ name, type, default_policy }: Template, others: Policy[]): Policy {
  const { rate_schedule, ...parameters } = default_policy;
  const taken = new Set(others.map((policy) => say(policy.name)));
  let number = 1;
  const numbered = () => (number === 1 ? say(name) : `${say(name)} (${number})`);
  while (taken.has(numbered())) number++;
  return { name: both(numbered), policy_type: type, rate_schedule, parameters };
}

/** What a run and a saved set send to the server. */
export function policiesRequest(policies: Policy[]): PortfolioPolicyRequest[] {
  return policies.map(({ name, policy_type, rate_schedule, parameters }) => {
    // The server ignores these three when they are among the other parameters
    const { exemptions, thresholds, covered_categories, ...extra_params } = parameters;
    return {
      name,
      policy_type,
      rate_schedule,
      exemptions: (exemptions ?? []) as Record<string, unknown>[],
      thresholds: (thresholds ?? []) as Record<string, unknown>[],
      covered_categories: (covered_categories ?? []) as string[],
      extra_params,
    };
  });
}

export const yearsOf = ({ startYear, endYear }: Years): number[] =>
  Array.from({ length: Math.max(0, endYear - startYear + 1) }, (_, i) => startYear + i);

/** The years simulated for which a policy gives no rate: the server refuses such a run. */
export const missingRates = (policy: Policy, years: Years): number[] =>
  yearsOf(years).filter((year) => policy.rate_schedule[year] === undefined);

/** "€44.6 per tonne", or "€44.6 to €65 per tonne" when the rate changes over the years simulated. */
export function rateText(policy: Policy, years: Years): string {
  const rates = yearsOf(years).flatMap((year) => policy.rate_schedule[year] ?? []);
  if (rates.length === 0) return t.policies.noRate;
  const [low, high] = [Math.min(...rates), Math.max(...rates)].map(formatRate);
  return t.policies.perTonne(low === high ? low : t.to(low, high));
}

/** The fuels that at least one of the policies taxes, or the other ones, as the server names them. */
export const fuelsOf = (policies: Policy[], taxed = true): Fuel[] =>
  FUELS.filter((fuel) => taxed === policies.some(({ parameters }) =>
    (parameters.covered_categories as string[] | undefined)?.includes(fuel) ?? false));

/** "motor fuels and natural gas". */
export const fuelsText = (fuels: readonly Fuel[]): string => listText(fuels.map((fuel) => t.theFuels[fuel])) || t.noFuel;

/** "Carbon tax, €80 per tonne on motor fuels". Fuels are only named when some are left out. */
export const policiesText = (policies: Policy[], years: Years): string =>
  policies.map((policy) => {
    if (!hasForm(policy.policy_type)) return say(policy.name);
    const only = fuelsOf([policy], false).length > 0;
    return t.policies.withRate(say(policy.name), rateText(policy, years), only ? fuelsText(fuelsOf([policy])) : null);
  }).join(" + ");

/** "2026, 2027 and 2028". */
export const listText = (items: readonly (string | number)[]): string =>
  items.length < 2 ? items.join("") : `${items.slice(0, -1).join(", ")}${t.and}${items[items.length - 1]}`;

const byTenth = (values: Record<string, unknown>): string =>
  TENTHS.map((tenth) => formatExact(Number(values[tenth] ?? 1))).join(" · ");

function revenueText(redistribution: string, shares: Record<string, unknown>): string {
  if (redistribution === "") return t.policies.kept;
  if (redistribution === "lump_sum") return t.policies.paidBackEqually;
  return redistribution === "progressive_dividend" ? t.policies.paidBackByTenth(byTenth(shares)) : t.policies.unknownUse(redistribution);
}

/** How a carbon tax changes with fuels and with income, and what becomes of its revenue. */
export function policyText({ policy_type, parameters }: Policy): string[] {
  if (!hasForm(policy_type)) return [t.policies.noForm];
  const exemptions = (parameters.exemptions ?? []) as { category?: string; rate_reduction?: number }[];
  const thresholds = (parameters.thresholds ?? []) as Record<string, unknown>[];
  const weights = (parameters.income_weights ?? {}) as Record<string, unknown>;
  const redistribution = String(parameters.redistribution_type ?? "");
  // A tax that pays nothing back can also give the scale of its rate as weights
  const scale = thresholds.find(({ name }) => name === "progressive_rate_multipliers")
    ?? (redistribution === "" && Object.keys(weights).length > 0 ? weights : null);

  return [
    ...exemptions.map(({ category = "", rate_reduction = 0 }) =>
      t.policies.lower(formatPercent(rate_reduction), t.theFuels[category as Fuel] ?? category)),
    ...(scale ? [t.policies.multiplied(byTenth(scale))] : []),
    revenueText(redistribution, weights),
  ];
}
