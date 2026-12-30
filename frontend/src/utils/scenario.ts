// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** How a scenario starts, changes, is called and is sent to the server. */

import type { GroupColumnsResponse, InvestmentDecisions, PopulationLibraryItem, RunRequest } from "@/api/types";
import { example } from "@/data/example";
import { both, say, t, type Written } from "@/language";
import type { Scenario } from "@/types/workspace";
import { whyNoInvestment } from "@/utils/investment";
import { fuelsOf, listText, missingRates, policiesRequest, policiesText } from "@/utils/policies";
import { missingColumns } from "@/utils/results-kept";

const MAX_YEARS = 50;

export function newScenario(): Scenario {
  return {
    name: "",
    policies: [],
    savedSet: null,
    policiesChanged: false,
    populationId: "",
    settings: {
      startYear: 2026, // First year of the carbon taxes shipped with the server
      endYear: 2030,
      compareWith: "current_law",
      investmentDecisions: false,
      keep: "households",
      groupBy: [],
    },
    lastRunId: null,
  };
}

export const exampleScenario = (): Scenario => ({ ...newScenario(), ...example() });

export type ScenarioChange = Partial<Pick<Scenario, "policies" | "populationId" | "settings">>;

/**
 * The scenario after a change of the user: its last run no longer shows it. A name that the screen made
 * described what it was, so it goes too. A name that the user wrote stays.
 */
export function changed(scenario: Scenario, change: ScenarioChange): Scenario {
  const { policies } = change;
  return {
    ...scenario,
    ...change,
    name: typeof scenario.name === "string" ? scenario.name : "",
    // Without any policy left, there is nothing to save in the set
    savedSet: policies?.length === 0 ? null : scenario.savedSet,
    policiesChanged: policies ? policies.length > 0 : scenario.policiesChanged,
    lastRunId: null,
  };
}

/** Whether two scenarios simulate the same thing. For an answer that comes late: what it is about may have changed. */
export const sameInputs = (a: Scenario, b: Scenario): boolean =>
  a.policies === b.policies && a.populationId === b.populationId && a.settings === b.settings;

/** The saved set that the policies come from, and whether they still are the ones of the set. */
export const savedSetText = ({ savedSet, policiesChanged }: Scenario): string | null =>
  savedSet && (policiesChanged ? t.sets.modified(savedSet.name) : savedSet.name);

/** What the screen and the results call a scenario, or empty when there is nothing to simulate. */
export const scenarioTitle = (scenario: Scenario): string =>
  say(scenario.name) || savedSetText(scenario) || policiesText(scenario.policies, scenario.settings);

/** The same for a run or a saved scenario, which keep it: the words of the user, or a name in both languages. */
export const keptTitle = (scenario: Scenario): Written => both(() => scenarioTitle(scenario));

/** Where the policies are saved: in a set, with a scenario or nowhere. Opening something else then loses them. */
export function whereSaved(scenario: Scenario, saved: Scenario[]): { text: string | null; nowhere: boolean } {
  const { policies, policiesChanged } = scenario;
  const same = JSON.stringify(policies);
  const withScenario = saved.find((other) => JSON.stringify(other.policies) === same);
  const nowhere = policiesChanged && !withScenario;
  return {
    nowhere,
    text: savedSetText(scenario) ?? (withScenario ? t.sets.withScenario(say(withScenario.name)) : nowhere ? t.sets.nowhere : null),
  };
}

export function runRequest(scenario: Scenario): RunRequest {
  const { policies, populationId, settings } = scenario;
  return {
    portfolio_name: keptTitle(scenario),
    policies: policiesRequest(policies),
    start_year: settings.startYear,
    end_year: settings.endYear,
    population_id: populationId,
    compare_with: settings.compareWith,
    investment_decisions: settings.investmentDecisions,
    keep: settings.keep,
    group_by: settings.keep === "groups" ? settings.groupBy : [],
  };
}

interface Known {
  populations: PopulationLibraryItem[];
  /** What the server says of the population, or null while it is unknown: the run then says what is wrong. */
  investment: InvestmentDecisions | null;
  groupColumns: GroupColumnsResponse | null;
}

/** What the policies lack to be simulated. */
export const whatPoliciesLack = ({ policies, settings }: Scenario): string[] =>
  policies.flatMap((policy) => {
    const years = missingRates(policy, settings);
    return [
      ...(years.length > 0 ? [t.whyNoRun.noRate(say(policy.name), listText(years))] : []),
      ...(policy.policy_type === "carbon_tax" && fuelsOf([policy]).length === 0 ? [t.whyNoRun.noFuel(say(policy.name))] : []),
    ];
  });

/** Whether the population chosen was deleted since. Not known while the library is empty: it may still be loading. */
export const populationIsGone = ({ populationId }: Scenario, populations: PopulationLibraryItem[]): boolean =>
  populationId !== "" && populations.length > 0 && !populations.some(({ id }) => id === populationId);

/** What prevents the run, and where to fix it. */
export function whyNoRun(scenario: Scenario, known: Known): string[] {
  const { policies, populationId, settings } = scenario;
  const { startYear, endYear, investmentDecisions, keep, groupBy } = settings;
  const noInvestment = investmentDecisions && known.investment ? whyNoInvestment(known.investment, startYear) : null;
  const missing = keep === "groups" && known.groupColumns ? missingColumns(groupBy, known.groupColumns) : [];
  return [
    ...(policies.length === 0 ? [t.whyNoRun.noPolicy] : []),
    ...whatPoliciesLack(scenario),
    ...(populationId === "" ? [t.whyNoRun.noPopulation] : []),
    ...(populationIsGone(scenario, known.populations) ? [t.whyNoRun.populationGone] : []),
    ...(startYear > endYear ? [t.whyNoRun.yearsReversed] : []),
    ...(endYear - startYear >= MAX_YEARS ? [t.whyNoRun.tooManyYears(MAX_YEARS)] : []),
    ...(noInvestment ? [noInvestment] : []),
    ...(missing.length > 0 ? [t.whyNoRun.noColumn(missing.join(", "))] : []),
  ];
}
