// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The policies of a scenario: made from a template, told in words, and as the server receives them. */

import type { Decision, Parameter, Policy, PopulationLibraryItem, PortfolioPolicyRequest, StartingPoint, Template, Unit } from "@/api/types";
import { both, say, t, type Written } from "@/language";
import type { RunSettings } from "@/types/workspace";
import { type AidChanges, aidGiven, aidText, amountIn, changeable, decisionOf, isAid, isRead, notFilled } from "@/utils/decisions";
import { formatExact, formatPercent, formatRate, toPercent } from "@/utils/formatters";
import { type About, isTransfer, rulesOf, rulesText } from "@/utils/rules";

export type Years = Pick<RunSettings, "startYear" | "endYear">;

/** What a carbon tax can apply to, as the server names it. */
export type Fuel = "transport_fuel" | "heating_fuel" | "natural_gas";
export const FUELS: readonly Fuel[] = ["transport_fuel", "heating_fuel", "natural_gas"];

const TENTHS = Array.from({ length: 10 }, (_, i) => `decile_${i + 1}`);

/** A new policy with the values of a template, and a name that no other policy of the scenario has. */
export function policyFromTemplate({ name, type, default_policy }: Template, others: Policy[]): Policy {
  const { rate_schedule, ...parameters } = default_policy;
  const taken = new Set(others.map((policy) => say(policy.name)));
  let number = 1;
  const numbered = () => (number === 1 ? say(name) : `${say(name)} (${number})`);
  while (taken.has(numbered())) number++;
  return { name: both(numbered), policy_type: type, rate_schedule, parameters };
}

/**
 * A reform of the income tax. It is simulated alone, for the only year whose incomes are known, on tax households:
 * the server refuses anything else.
 */
const TAX_REFORM = "tax_benefit";
export const isTaxReform = (policies: Pick<Policy, "policy_type">[]): boolean =>
  policies.some(({ policy_type }) => policy_type === TAX_REFORM);

/** Which results of its own a run has: the tax that households pay, those who are entitled to a voucher. */
export const kindsOf = (types: string[]): { tax: boolean; onlyTax: boolean; voucher: boolean } => ({
  tax: types.includes("carbon_tax"),
  onlyTax: types.every((type) => type === "carbon_tax"),
  voucher: types.includes("energy_voucher"),
});

/** Whether these runs only change what is given for what households choose: an aid changes no income. */
export const onlyAids = (runs: { policy_types: string[] }[]): boolean => runs.every(({ policy_types }) => policy_types.every((policy_type) => isAid({ policy_type })));

/** "no carbon tax and no energy voucher", or "taxe carbone ni chèque énergie" after the French for "without". */
const missing = (names: Written[]): string =>
  [...new Set(names.map((name) => t.missing.one(say(name))))].join(t.missing.between) || t.missing.any;

/** What the effects of a run start from: "today's law", or "no carbon tax and no energy voucher" from the names of its policies. */
export const pointText = (compared: StartingPoint, names: Written[]): string =>
  (compared === "none" ? t.points.none(missing(names)) : t.points[compared]);
/** The same, after "income". */
export const underText = (compared: StartingPoint, names: Written[]): string =>
  (compared === "none" ? t.under.none(missing(names)) : t.under[compared]);

/** The names of these policies, one for each type, or of what they replace in the law. */
export const namesOf = (policies: Policy[], templates: Template[], name: "type_name" | "law_name"): Written[] =>
  [...new Set(policies.map(({ policy_type }) => policy_type))]
    .flatMap((type) => templates.find((template) => template.type === type)?.[name] ?? []);

/** Why this policy cannot join these ones, or null: the server refuses such a set. */
export function whyNotWith(policy: Policy, policies: Policy[], templates: Template[]): string | null {
  if (policies.length === 0) return null;
  if (isTaxReform([...policies, policy])) return t.policies.alone;
  // Two policies cannot change the same values of the law, or of a decision
  const sameValues = (other: Policy) => other.policy_type === policy.policy_type
    && (isAid(policy) ? decisionOf(other) === decisionOf(policy) : parametersOf(policy, templates).length > 0);
  return policies.some(sameValues) ? t.policies.already : null;
}

/** What the rows of a population must stand for with these policies. */
export const unitFor = (policies: Policy[]): Unit => (isTaxReform(policies) ? "tax_household" : "household");

/** Why these policies cannot be simulated on a population, or null. */
export function whyNotOn({ unit }: Pick<PopulationLibraryItem, "unit">, policies: Policy[]): string | null {
  return policies.length === 0 || unit === unitFor(policies) ? null : t.populations.wrongUnit[unit];
}

/** The values of the law that a policy changes, by name. Null for one that was typed and cannot be read. */
export type Changes = Record<string, number | null>;
export const changesOf = ({ parameters }: Policy): Changes => (parameters.changes ?? {}) as Changes;

/** What a user can change in a policy. */
export const parametersOf = ({ policy_type }: Pick<Policy, "policy_type">, templates: Template[]): Parameter[] =>
  templates.find(({ type }) => type === policy_type)?.parameters ?? [];

/** Whether a policy has a value for each year, a rate or what multiplies its amounts, or only changes the law. */
export const hasYearlyValues = (policy: Policy, templates: Template[]): boolean => {
  const { rate_schedule } = templates.find(({ type }) => type === policy.policy_type)?.default_policy ?? policy;
  return Object.keys(rate_schedule).length > 0;
};

/**
 * A reform of the income tax with these values. A reform of the list has its name and its source as long as it has its
 * very values: any other one is the choice of the user.
 */
export function taxReformWith(changes: Changes, templates: Template[]): Policy {
  const written = (some: unknown) => JSON.stringify(Object.entries(some as Changes).sort());
  const known = templates.find(({ type, default_policy }) =>
    type === TAX_REFORM && written(default_policy.changes) === written(changes));
  return known
    ? policyFromTemplate(known, [])
    : { name: both(() => t.policies.fromLaw), policy_type: TAX_REFORM, rate_schedule: {}, parameters: { changes } };
}

/** The policy with other values of the law. */
export const withChanges = (policy: Policy, changes: Changes, templates: Template[]): Policy =>
  (isTaxReform([policy]) ? taxReformWith(changes, templates) : { ...policy, parameters: { ...policy.parameters, changes } });

/** The decision that an aid is for, when it is known. */
export const decisionIn = (policy: Policy, templates: Template[]): Decision | undefined =>
  (isAid(policy) ? templates.find(({ decision }) => decision?.id === decisionOf(policy))?.decision : undefined);

/** The values of a policy that a run cannot use: those that cannot be read, or out of their bounds. */
export function wrongValues(policy: Policy, templates: Template[]): Pick<Parameter, "label">[] {
  const decision = decisionIn(policy, templates);
  if (decision) {
    const changes = changesOf(policy) as AidChanges;
    return [
      ...changeable(decision).filter((parameter) => !isRead(amountIn(parameter, changes).value)),
      ...notFilled(decision, changes).map((label) => ({ label: { en: label, fr: label } })),
    ];
  }
  return parametersOf(policy, templates).filter((parameter) => {
    const value = changesOf(policy)[parameter.name];
    return value === null || (value !== undefined && isOutOfBounds(parameter, value));
  });
}

export const isOutOfBounds = ({ lowest, highest }: Parameter, value: number): boolean => value < lowest || value > highest;

/** "11 %" or "10 064". */
export const figureText = ({ percent }: Parameter, value: number): string =>
  (percent ? t.percent(formatExact(toPercent(value))) : formatExact(value));

/** "11 %", or "10 064 € de revenu imposable par part". */
export const valueText = (parameter: Parameter, value: number): string =>
  figureText(parameter, value) + (parameter.percent ? "" : `\u00a0${say(parameter.unit)}`);

/** "Taux de la 1re tranche imposée : 11 % au lieu de 14 %", for each value changed. */
const changesText = (policy: Policy, parameters: Parameter[]): string[] =>
  parameters.flatMap((parameter) => {
    const value = changesOf(policy)[parameter.name];
    if (value === undefined || value === null) return [];
    return [t.policies.changed(say(parameter.label), figureText(parameter, value), valueText(parameter, parameter.in_force))];
  });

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

/**
 * "€44.6 per tonne", or "€44.6 to €65 per tonne" when this changes over the years simulated. "amounts × 2" for a policy
 * whose amounts are in its parameters. Without years, it is about all those of the policy.
 */
export function rateText(policy: Policy, years: Years | null): string {
  const rates = years ? yearsOf(years).flatMap((year) => policy.rate_schedule[year] ?? []) : Object.values(policy.rate_schedule);
  if (rates.length === 0) return t.policies.noRate;
  const tax = policy.policy_type === "carbon_tax";
  const [low, high] = [Math.min(...rates), Math.max(...rates)].map((rate) => (tax ? formatRate(rate) : formatExact(rate)));
  const text = low === high ? low : t.to(low, high);
  return tax ? t.policies.perTonne(text) : t.policies.times(text);
}

/** The fuels that at least one of the policies taxes, or the other ones, as the server names them. */
export const fuelsOf = (policies: Policy[], taxed = true): Fuel[] =>
  FUELS.filter((fuel) => taxed === policies.some(({ parameters }) =>
    (parameters.covered_categories as string[] | undefined)?.includes(fuel) ?? false));

/** "motor fuels and natural gas". */
export const fuelsText = (fuels: readonly Fuel[]): string => listText(fuels.map((fuel) => t.theFuels[fuel])) || t.noFuel;

/**
 * One text per policy: "Carbon tax, €80 per tonne on motor fuels", "Energy voucher, amounts × 2" or "Aid: solar panels,
 * €1,000". Fuels are only named when some are left out. The values changed in the law, or in a decision, are named when
 * `templates` say what they are: a reform of the income tax is these values, one by one.
 */
export const policiesValues = (policies: Policy[], years: Years | null, templates: Template[] = []): string[] =>
  policies.flatMap((policy) => {
    if (isAid(policy)) {
      const decision = decisionIn(policy, templates);
      const given = aidGiven(policy, decision);
      return [given ? t.policies.withRate(say(policy.name), given, null) : [say(policy.name), ...aidText(policy, decision)].join(" · ")];
    }
    if (isTransfer(policy)) {
      const { amount } = rulesOf(policy);
      return [typeof amount === "number" ? t.policies.withRate(say(policy.name), formatRate(amount), null) : say(policy.name)];
    }
    const values = changesText(policy, parametersOf(policy, templates));
    if (!hasYearlyValues(policy, templates)) return values.length > 0 ? values : [say(policy.name)];
    const only = policy.policy_type === "carbon_tax" && fuelsOf([policy], false).length > 0;
    const unnamed = values.length === 0 && Object.keys(changesOf(policy)).length > 0;
    return [[
      t.policies.withRate(say(policy.name), rateText(policy, years), only ? fuelsText(fuelsOf([policy])) : null),
      ...(unnamed ? [t.policies.otherValues] : values),
    ].join(" · ")];
  });

export const policiesText = (policies: Policy[], years: Years | null, templates: Template[] = []): string =>
  policiesValues(policies, years, templates).join(isTaxReform(policies) ? " · " : " + ");

/** "Carbon tax" from "carbon tax". */
export const capital = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);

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

/** How a carbon tax changes with fuels and with income, and what becomes of its revenue; or what another policy changes. */
export function policyText(policy: Policy, templates: Template[] = [], about: About = null): string[] {
  const { policy_type, parameters } = policy;
  if (isAid(policy)) return aidText(policy, decisionIn(policy, templates), about);
  if (isTransfer(policy)) return rulesText(policy, about);
  if (policy_type !== "carbon_tax") return changesText(policy, parametersOf(policy, templates));
  const exemptions = (parameters.exemptions ?? []) as { category?: string; rate_reduction?: number }[];
  const thresholds = (parameters.thresholds ?? []) as Record<string, unknown>[];
  const weights = (parameters.income_weights ?? {}) as Record<string, unknown>;
  const redistribution = String(parameters.redistribution_type ?? "");
  const scale = thresholds.find(({ name }) => name === "progressive_rate_multipliers");

  return [
    ...exemptions.map(({ category = "", rate_reduction = 0 }) =>
      t.policies.lower(formatPercent(rate_reduction), t.theFuels[category as Fuel] ?? category)),
    ...(scale ? [t.policies.multiplied(byTenth(scale))] : []),
    revenueText(redistribution, weights),
  ];
}
