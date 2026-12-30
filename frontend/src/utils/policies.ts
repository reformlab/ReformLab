// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The policies of a scenario: made from a template, told in words, and as the server receives them. */

import type { Policy, PortfolioPolicyRequest, Template } from "@/api/types";
import type { RunSettings } from "@/types/workspace";
import { formatExact, formatNumber } from "@/utils/formatters";

export type Years = Pick<RunSettings, "startYear" | "endYear">;

/** What a carbon tax can apply to: the names of the server, and those of the screen. */
export const FUELS: Record<string, string> = {
  transport_fuel: "motor fuels",
  heating_fuel: "heating oil",
  natural_gas: "natural gas",
};

const REVENUE: Record<string, string> = {
  "": "The State keeps what the tax brings in.",
  lump_sum: "All that the tax brings in is paid back, the same amount to every household.",
  progressive_dividend: "All that the tax brings in is paid back, more to some tenths of households than to others",
};

const TENTHS = Array.from({ length: 10 }, (_, i) => `decile_${i + 1}`);

/** A new policy with the values of a template, and a name that no other policy of the scenario has. */
export function policyFromTemplate({ name, type, default_policy }: Template, others: Policy[]): Policy {
  const { rate_schedule, ...parameters } = default_policy;
  const taken = new Set(others.map((policy) => policy.name));
  let number = 1;
  while (taken.has(number === 1 ? name : `${name} (${number})`)) number++;
  return { name: number === 1 ? name : `${name} (${number})`, policy_type: type, rate_schedule, parameters };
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
  if (rates.length === 0) return "no rate";
  const [low, high] = [Math.min(...rates), Math.max(...rates)].map((rate) => `€${formatExact(rate)}`);
  return `${low === high ? low : `${low} to ${high}`} per tonne`;
}

/** The fuels that at least one of the policies taxes, or the other ones, as the server names them. */
export const fuelsOf = (policies: Policy[], taxed = true): string[] =>
  Object.keys(FUELS).filter((fuel) => taxed === policies.some(({ parameters }) =>
    (parameters.covered_categories as string[] | undefined)?.includes(fuel) ?? false));

/** "motor fuels and natural gas". */
export const fuelsText = (fuels: string[]): string => listText(fuels.map((fuel) => FUELS[fuel])) || "no fuel";

/** "Carbon tax, €80 per tonne on motor fuels". Fuels are only named when some are left out. */
export const policiesText = (policies: Policy[], years: Years): string =>
  policies.map((policy) => {
    const only = policy.policy_type === "carbon_tax" && fuelsOf([policy], false).length > 0;
    return `${policy.name}, ${rateText(policy, years)}${only ? ` on ${fuelsText(fuelsOf([policy]))}` : ""}`;
  }).join(" + ");

/** "2026, 2027 and 2028". */
export const listText = (items: readonly (string | number)[]): string =>
  items.length < 2 ? items.join("") : `${items.slice(0, -1).join(", ")} and ${items[items.length - 1]}`;

const byTenth = (values: Record<string, unknown>): string =>
  `from the lowest tenth to the highest: ${TENTHS.map((tenth) => formatExact(Number(values[tenth] ?? 1))).join(" · ")}`;

/** How a carbon tax changes with fuels and with income, and what becomes of its revenue. */
export function policyText({ policy_type, parameters }: Policy): string[] {
  if (policy_type !== "carbon_tax") return ["Not simulated yet: a run with this policy is refused."];
  const exemptions = (parameters.exemptions ?? []) as { category?: string; rate_reduction?: number }[];
  const thresholds = (parameters.thresholds ?? []) as Record<string, unknown>[];
  const weights = (parameters.income_weights ?? {}) as Record<string, unknown>;
  const redistribution = String(parameters.redistribution_type ?? "");
  // A tax that pays nothing back can also give the scale of its rate as weights
  const scale = thresholds.find(({ name }) => name === "progressive_rate_multipliers")
    ?? (redistribution === "" && Object.keys(weights).length > 0 ? weights : null);

  return [
    ...exemptions.map(({ category = "", rate_reduction = 0 }) =>
      `The rate is ${formatNumber(rate_reduction * 100)}% lower on ${FUELS[category] ?? category}.`),
    ...(scale ? [`The rate is multiplied, ${byTenth(scale)}.`] : []),
    redistribution === "progressive_dividend"
      ? `${REVENUE[redistribution]}. Shares, ${byTenth(weights)}.`
      : REVENUE[redistribution] ?? `Unknown use of the revenue: ${redistribution}.`,
  ];
}
