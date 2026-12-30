// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** How a scenario starts, changes, is called and is sent to the server. */

import type { GroupColumnsResponse, InvestmentDecisions, PopulationLibraryItem, RunRequest } from "@/api/types";
import { EXAMPLE, EXAMPLE_NAME } from "@/data/example";
import type { Scenario } from "@/types/workspace";
import { whyNoInvestment } from "@/utils/investment";
import { listText, missingRates, policiesRequest, policiesText } from "@/utils/policies";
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

/** The scenario after a change of the user: its last run no longer shows it, and it is no longer the example. */
export function changed(scenario: Scenario, change: ScenarioChange): Scenario {
  const { policies } = change;
  return {
    ...scenario,
    ...change,
    name: scenario.name === EXAMPLE_NAME ? "" : scenario.name,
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

/** Whether opening something else would lose policies that are saved nowhere. */
export function losesPolicies({ policies, policiesChanged }: Scenario, saved: Scenario[]): boolean {
  const same = JSON.stringify(policies);
  return policiesChanged && !saved.some((other) => JSON.stringify(other.policies) === same);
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

/** What prevents the run, and where to fix it. */
export function whyNoRun({ policies, populationId, settings }: Scenario, known: Known): string[] {
  const { startYear, endYear, investmentDecisions, keep, groupBy } = settings;
  const noInvestment = investmentDecisions && known.investment ? whyNoInvestment(known.investment, startYear) : null;
  const missing = keep === "groups" && known.groupColumns ? missingColumns(groupBy, known.groupColumns) : [];
  return [
    ...(policies.length === 0 ? ["Choose a policy in step 1."] : []),
    ...policies.flatMap((policy) => {
      const years = missingRates(policy, settings);
      return years.length > 0 ? [`"${policy.name}" has no rate for ${listText(years)}: give one in step 1.`] : [];
    }),
    ...(populationId === "" ? ["Choose a population in step 2."] : []),
    ...(populationId !== "" && known.populations.length > 0 && !known.populations.some(({ id }) => id === populationId)
      ? ["The population of this scenario is no longer in the library: choose another one in step 2."]
      : []),
    ...(startYear > endYear ? ["The last year comes before the first one."] : []),
    ...(endYear - startYear >= MAX_YEARS ? [`A run covers ${MAX_YEARS} years at most.`] : []),
    ...(noInvestment ? [noInvestment] : []),
    ...(missing.length > 0 ? [`This population has no column ${missing.join(", ")} to group the results by.`] : []),
  ];
}
