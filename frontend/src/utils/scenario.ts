// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** How a scenario starts, changes, is called and is sent to the server. */

import type { Decision, GroupColumnsResponse, Policy, PopulationLibraryItem, RunRequest, Template, WrittenDecision } from "@/api/types";
import { example } from "@/data/example";
import { both, say, t, type Written } from "@/language";
import type { RunSettings, Scenario } from "@/types/workspace";
import { type AidChanges, aidOf, amountIn, decidedIn, decisionOf, findDecision, hasOtherGroups, isAid, notFilled, whyNotAided, whyNotDecided } from "@/utils/decisions";
import {
  changesOf, decisionIn, fuelsOf, hasYearlyValues, isTaxReform, listText, missingRates, policiesRequest, policiesText, whyNotOn, wrongValues, yearsOf,
} from "@/utils/policies";
import { isTransfer, isWritten, rulesOf } from "@/utils/rules";
import { missingColumns } from "@/utils/results-kept";
import { type Draft, type Form, samePurchase } from "@/utils/written-decision";

const MAX_YEARS = 50;

const newSettings = (): RunSettings => ({
  startYear: 2026, // First year of the carbon taxes shipped with the server
  endYear: 2030,
  compareWith: "current_law",
  decisions: [],
  keep: "households",
  groupBy: [],
});

export function newScenario(): Scenario {
  return {
    name: "",
    policies: [],
    savedSet: null,
    policiesChanged: false,
    populationId: "",
    ownDecisions: [],
    settings: newSettings(),
    lastRunId: null,
  };
}

export const exampleScenario = (): Scenario => ({ ...newScenario(), ...example() });

const isEmpty = (value: unknown) => value === "" || (value instanceof Object && Object.keys(value).length === 0);

/**
 * Whether two lists hold the same policies, or decisions, with the same values, whatever the order in which they were
 * typed. A template gives its empty parameters, a saved set does not.
 */
const sameValues = (a: unknown[], b: unknown[]): boolean => {
  const [one, other] = [a, b].map((list) => JSON.stringify(list, (_, value: unknown) =>
    (value instanceof Object && !Array.isArray(value)
      ? Object.fromEntries(Object.entries(value).filter(([, inside]) => !isEmpty(inside)).sort())
      : value)));
  return one === other;
};

export type ScenarioChange = Partial<Pick<Scenario, "policies" | "populationId" | "ownDecisions" | "settings">>;

/**
 * The scenario after a change of the user: its last run no longer shows it. A name that the screen made
 * described what it was, so it goes too. A name that the user wrote stays. Going from a carbon tax to a reform of the
 * income tax, or back, changes the years that can be simulated: step 3 starts again with those of the `templates`.
 */
export function changed(scenario: Scenario, change: ScenarioChange, templates: Template[]): Scenario {
  const { policies } = change;
  const reform = isTaxReform(policies ?? scenario.policies);
  const years = reform ? templates.find(({ type }) => isTaxReform([{ policy_type: type }])) : undefined;
  const settings = reform === isTaxReform(scenario.policies)
    ? scenario.settings
    : { ...newSettings(), ...(years ? { startYear: years.start_year, endYear: years.end_year } : {}) };
  return {
    ...scenario,
    settings,
    ...change,
    name: typeof scenario.name === "string" ? scenario.name : "",
    // Without any policy left, there is nothing to save in the set
    savedSet: policies?.length === 0 ? null : scenario.savedSet,
    policiesChanged: policies
      ? policies.length > 0 && (scenario.savedSet === null || !sameValues(policies, scenario.savedSet.policies))
      : scenario.policiesChanged,
    lastRunId: null,
  };
}

/** The decisions of a run that are the same purchase as this one. */
const rivalsOf = (written: WrittenDecision, taken: string[], decisions: Decision[]): Decision[] =>
  taken.flatMap((id) => decisions.find((decision) => decision.id === id && id !== written.id && samePurchase(decision.written, written)) ?? []);

/** What changes when the user turns a decision on: it takes the place of the same purchase, a copy for example, and its aid. */
export function turnedOn({ policies, settings }: Scenario, written: Draft, decisions: Decision[]) {
  const replaced = rivalsOf(written, [...new Set([...policies.filter(isAid).map(decisionOf), ...settings.decisions])], decisions);
  const ids = replaced.map(({ id }) => id);
  const aided = policies.find((policy) => isAid(policy) && ids.includes(decisionOf(policy)));
  const alone = !policies.some((policy) => isAid(policy) && decisionOf(policy) === written.id);
  return {
    replaced,
    withAid: aided !== undefined && alone,
    change: {
      ...(aided && alone ? { policies: policies.map((policy) => (policy === aided ? aidOf(policy, written) : policy)) } : {}),
      settings: { ...settings, decisions: [...new Set([...settings.decisions.filter((id) => !ids.includes(id)), written.id])] },
    },
  };
}

/** Whether two scenarios simulate the same thing. For an answer that comes late: what it is about may have changed. */
export const sameInputs = (a: Scenario, b: Scenario): boolean =>
  a.policies === b.policies && a.populationId === b.populationId && a.ownDecisions === b.ownDecisions && a.settings === b.settings;

/** The saved set that the policies come from, and whether they still are the ones of the set. */
export const savedSetText = ({ savedSet, policiesChanged }: Scenario): string | null =>
  savedSet && (policiesChanged ? t.sets.modified(savedSet.name) : savedSet.name);

/** What the screen and the results call a scenario, or empty when there is nothing to simulate. */
export function scenarioTitle(scenario: Scenario, templates: Template[]): string {
  // The values of a reform of the income tax are too many for a title
  const known = isTaxReform(scenario.policies) ? [] : templates.filter(({ decision }) => decision);
  return say(scenario.name) || savedSetText(scenario) || policiesText(scenario.policies, scenario.settings, known);
}

/** The same for a run or a saved scenario, which keep it: the words of the user, or a name in both languages. */
export const keptTitle = (scenario: Scenario, templates: Template[]): Written => both(() => scenarioTitle(scenario, templates));

/** The decisions of a run as the server receives them: the user's own ones in full. */
function decisionsRequest({ policies, ownDecisions, settings }: Scenario, decisions: Decision[]): (string | WrittenDecision)[] {
  return decidedIn(policies, settings.decisions, decisions).map((id) => ownDecisions.find((own) => own.id === id) ?? id);
}

/** What changes when the user deletes a decision that they wrote: its aid goes with it. */
export function withoutDecision({ policies, ownDecisions, settings }: Scenario, id: string): ScenarioChange {
  const others = policies.filter((policy) => !(isAid(policy) && decisionOf(policy) === id));
  return {
    ...(others.length < policies.length ? { policies: others } : {}),
    ownDecisions: ownDecisions.filter((own) => own.id !== id),
    settings: { ...settings, decisions: settings.decisions.filter((other) => other !== id) },
  };
}

/** What is typed about a decision, kept in the scenario by its `formKey`. Null forgets it. */
export function withDraft(scenario: Scenario, key: string, form: Form | null): Scenario {
  const { drafts = {}, ...rest } = scenario;
  if ((drafts[key] ?? null) === form) return scenario;
  const next = Object.entries({ ...drafts, [key]: form }).filter((entry): entry is [string, Form] => entry[1] !== null);
  return next.length > 0 ? { ...rest, drafts: Object.fromEntries(next) } : rest;
}

/** What a user makes in a scenario, and can lose. */
export type Made = "policies" | "decisions" | "drafts";
const MADE: readonly Made[] = ["policies", "decisions", "drafts"];

/**
 * What the user made that is saved nowhere, neither in a set nor with a scenario: opening something else loses it. A set
 * holds policies only.
 */
export function notSaved({ policies, policiesChanged, ownDecisions, drafts }: Scenario, saved: Scenario[]): Made[] {
  const lost: Record<Made, boolean> = {
    policies: policiesChanged && !saved.some((other) => sameValues(other.policies, policies)),
    decisions: ownDecisions.length > 0 && !saved.some((other) => sameValues(other.ownDecisions, ownDecisions)),
    drafts: drafts !== undefined && !saved.some((other) => sameValues([other.drafts], [drafts])),
  };
  return MADE.filter((made) => lost[made]);
}

/** Where the policies and the decisions are saved, or null for an example that nobody changed. */
export function whereSaved(scenario: Scenario, saved: Scenario[]): string | null {
  const lost = notSaved(scenario, saved).filter((made) => made !== "drafts"); // the button that opens it says it is a draft
  const set = savedSetText(scenario);
  if (set) return lost.includes("decisions") ? t.sets.withoutDecisions(set) : set;
  if (lost.length > 0) return t.sets.nowhere;
  const same = saved.find(({ policies, ownDecisions }) => sameValues(policies, scenario.policies) && sameValues(ownDecisions, scenario.ownDecisions));
  return same ? t.sets.withScenario(say(same.name)) : null;
}

export function runRequest(scenario: Scenario, templates: Template[], decisions: Decision[]): RunRequest {
  const { policies, populationId, settings } = scenario;
  return {
    portfolio_name: keptTitle(scenario, templates),
    policies: policiesRequest(policies),
    start_year: settings.startYear,
    end_year: settings.endYear,
    population_id: populationId,
    compare_with: settings.compareWith,
    decisions: decisionsRequest(scenario, decisions),
    keep: settings.keep,
    group_by: settings.keep === "groups" ? settings.groupBy : [],
  };
}

interface Known {
  populations: PopulationLibraryItem[];
  /** What households can decide. While one is unknown, the run says what is wrong with it. */
  decisions: Decision[];
  /** What the server says of the population, or null while it is unknown. */
  groupColumns: GroupColumnsResponse | null;
  templates: Template[];
}

/** What the values changed by a policy lack: the server neither runs nor keeps such a policy. */
export const whatValuesLack = (policy: Policy, templates: Template[]): string[] =>
  isTransfer(policy) ? (isWritten(rulesOf(policy)) ? [] : [t.whyNoRun.notWritten(say(policy.name))]) : !hasYearlyValues(policy, templates) && Object.keys(changesOf(policy)).length === 0
    ? [isAid(policy) ? t.whyNoRun.noAid(say(policy.name)) : t.whyNoRun.noChange]
    : wrongValues(policy, templates).map(({ label }) => t.whyNoRun.wrongValue(say(label)));

/**
 * Why an aid is for nothing, or null: a set of policies holds the aid, not the decision that a user wrote. Not known while
 * the list of decisions is empty.
 */
export const whyNoDecision = (policy: Policy, { ownDecisions }: Scenario, decisions: Decision[]): string | null =>
  isAid(policy) && decisions.length > 0 && ![...ownDecisions, ...decisions].some(({ id }) => id === decisionOf(policy))
    ? t.whyNoRun.noDecision(say(policy.name)) : null;

/** What the policies lack to be simulated. */
export const whatPoliciesLack = (scenario: Scenario, templates: Template[], decisions: Decision[]): string[] =>
  scenario.policies.flatMap((policy) => {
    const noDecision = whyNoDecision(policy, scenario, decisions);
    if (noDecision) return [noDecision];
    const { settings } = scenario;
    const years = hasYearlyValues(policy, templates) ? missingRates(policy, settings) : [];
    const lacking = whatValuesLack(policy, templates);
    const decision = decisionIn(policy, templates);
    const notEveryYear = isTransfer(policy) ? !isWritten(rulesOf(policy), yearsOf(settings))
      : decision !== undefined && notFilled(decision, changesOf(policy) as AidChanges, yearsOf(settings)).length > 0;
    return [
      ...lacking,
      ...(lacking.length === 0 && notEveryYear ? [t.whyNoRun.notEveryYear(say(policy.name))] : []),
      ...(years.length > 0 ? [t.whyNoRun.noRate(say(policy.name), listText(years))] : []),
      ...(policy.policy_type === "carbon_tax" && fuelsOf([policy]).length === 0 ? [t.whyNoRun.noFuel(say(policy.name))] : []),
    ];
  });

/** Whether the population chosen was deleted since. Not known while the library is empty: it may still be loading. */
export const populationIsGone = ({ populationId }: Scenario, populations: PopulationLibraryItem[]): boolean =>
  populationId !== "" && populations.length > 0 && !populations.some(({ id }) => id === populationId);

/** Why a population does not suit the policies, or an aid among them, or null. */
export function whyNotThisPopulation(
  policies: Policy[], populationId: string, populations: PopulationLibraryItem[], decisions: Decision[],
): string | null {
  const population = populations.find(({ id }) => id === populationId);
  if (!population) return null;
  return whyNotOn(population, policies)
    ?? whyNotTaken(decidedIn(policies, [], decisions), populationId, populations, decisions)
    ?? policies.filter(isAid).map((policy) => {
      const decision = findDecision(decisionOf(policy), decisions, populationId);
      return decision ? whyNotAided(decision, changesOf(policy) as AidChanges, decisions, populations) : null;
    }).find((why) => why !== null) ?? null;
}

/** Why households of this population cannot take one of these decisions, or null. */
function whyNotTaken(ids: string[], populationId: string, populations: PopulationLibraryItem[], decisions: Decision[]): string | null {
  for (const id of ids) {
    const decision = findDecision(id, decisions, populationId);
    const why = decision ? whyNotDecided(decision, populationId, populations) : null;
    if (why) return why;
  }
  return null;
}

/** What prevents the run, and where to fix it. */
export function whyNoRun(scenario: Scenario, known: Known): string[] {
  const { policies, populationId, settings } = scenario;
  const { startYear, endYear, compareWith, keep, groupBy } = settings;
  const taken = decidedIn(policies, settings.decisions, known.decisions);
  const late = taken.map((id) => findDecision(id, known.decisions, populationId))
    .filter((decision) => decision && decision.first_year !== null && startYear < decision.first_year);
  const unsuited = whyNotThisPopulation(policies, populationId, known.populations, known.decisions);
  const undecided = unsuited ? null : whyNotTaken(taken, populationId, known.populations, known.decisions);
  const twice = taken.map((id) => findDecision(id, known.decisions, populationId))
    .map((decision) => decision && [decision, ...rivalsOf(decision.written, taken, known.decisions)]).find((same) => same && same.length > 1);
  const missing = keep === "groups" && known.groupColumns ? missingColumns(groupBy, known.groupColumns) : [];
  const elsewhere = policies.filter((policy) => {
    const decision = isAid(policy) ? findDecision(decisionOf(policy), known.decisions, populationId) : undefined;
    return decision && known.groupColumns && decision.parameters.some((parameter) => hasOtherGroups(amountIn(parameter, changesOf(policy) as AidChanges), decision, known.groupColumns!));
  });
  return [
    ...(policies.length === 0 ? [t.whyNoRun.noPolicy] : []),
    ...whatPoliciesLack(scenario, known.templates, known.decisions),
    ...(populationId === "" ? [t.whyNoRun.noPopulation] : []),
    ...(populationIsGone(scenario, known.populations) ? [t.whyNoRun.populationGone] : []),
    ...(unsuited ? [t.whyNoRun.otherPopulation(unsuited)] : []),
    ...elsewhere.map((policy) => t.whyNoRun.otherGroups(say(policy.name))),
    ...(undecided ? [t.whyNoRun.turnOff(undecided)] : []),
    ...(twice ? [t.whyNoRun.twice(listText(twice.map(({ name }) => t.quoted(say(name)))))] : []),
    ...(startYear > endYear ? [t.whyNoRun.yearsReversed] : []),
    ...(endYear - startYear >= MAX_YEARS ? [t.whyNoRun.tooManyYears(MAX_YEARS)] : []),
    ...late.map((decision) => t.whyNoRun.decidedFrom(say(decision!.name), decision!.first_year!)),
    ...(compareWith === "none" && taken.length > 0 && !policies.some(({ policy_type }) => policy_type === "carbon_tax") ? [t.whyNoRun.aidFromLaw] : []),
    ...(missing.length > 0 ? [t.whyNoRun.noColumn(missing.join(", "))] : []),
  ];
}
