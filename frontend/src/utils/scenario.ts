// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** How a scenario starts, changes, is called and is sent to the server. */

import type { GroupColumnsResponse, InvestmentDecisions, PopulationLibraryItem, RunRequest } from "@/api/types";
import { EXAMPLE, EXAMPLE_NAME } from "@/data/example";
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

export const exampleScenario = (): Scenario => ({ ...newScenario(), ...EXAMPLE });

export type ScenarioChange = Partial<Pick<Scenario, "policies" | "populationId" | "settings">>;

/**
 * The scenario after a change of the user: its last run no longer shows it. A name that the screen made
 * described what it was, so it goes too. A name that the user wrote stays.
 */
export function changed(scenario: Scenario, change: ScenarioChange): Scenario {
  const { policies } = change;
  const madeHere = [EXAMPLE_NAME, policiesText(scenario.policies, scenario.settings)];
  return {
    ...scenario,
    ...change,
    name: madeHere.includes(scenario.name) ? "" : scenario.name,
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
  savedSet && `${savedSet.name}${policiesChanged ? " (modified)" : ""}`;

/** What the screen and the results call a scenario, or empty when there is nothing to simulate. */
export const scenarioTitle = (scenario: Scenario): string =>
  scenario.name || savedSetText(scenario) || policiesText(scenario.policies, scenario.settings);

/** Where the policies are saved: in a set, with a scenario or nowhere. Opening something else then loses them. */
export function whereSaved(scenario: Scenario, saved: Scenario[]): { text: string | null; nowhere: boolean } {
  const { policies, policiesChanged } = scenario;
  const same = JSON.stringify(policies);
  const withScenario = saved.find((other) => JSON.stringify(other.policies) === same);
  const nowhere = policiesChanged && !withScenario;
  return {
    nowhere,
    text: savedSetText(scenario) ?? (withScenario ? `Saved with the scenario "${withScenario.name}"` : nowhere ? "Not saved" : null),
  };
}

export function runRequest(scenario: Scenario): RunRequest {
  const { policies, populationId, settings } = scenario;
  return {
    portfolio_name: scenarioTitle(scenario),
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
      ...(years.length > 0 ? [`"${policy.name}" has no rate for ${listText(years)}: give one in step 1.`] : []),
      ...(policy.policy_type === "carbon_tax" && fuelsOf([policy]).length === 0 ? [`"${policy.name}" taxes no fuel: tick one in step 1.`] : []),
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
    ...(policies.length === 0 ? ["Choose a policy in step 1."] : []),
    ...whatPoliciesLack(scenario),
    ...(populationId === "" ? ["Choose a population in step 2."] : []),
    ...(populationIsGone(scenario, known.populations)
      ? ["The population of this scenario is no longer in the library: choose another one in step 2."]
      : []),
    ...(startYear > endYear ? ["The last year comes before the first one."] : []),
    ...(endYear - startYear >= MAX_YEARS ? [`A run covers ${MAX_YEARS} years at most.`] : []),
    ...(noInvestment ? [noInvestment] : []),
    ...(missing.length > 0 ? [`This population has no column ${missing.join(", ")} to group the results by.`] : []),
  ];
}
