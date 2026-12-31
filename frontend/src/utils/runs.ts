// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What the screen calls a run. Everything is read in the run: the scenario or the library may have changed since. */

import type { ResultListItem, Template } from "@/api/types";
import { say, t } from "@/language";
import { formatTimestamp } from "@/utils/formatters";
import { pointText, policiesText, policiesValues } from "@/utils/policies";

/** The years of a run, or null when it cannot be read. */
const yearsOf = ({ start_year, end_year }: ResultListItem) =>
  (start_year === null || end_year === null ? null : { startYear: start_year, endYear: end_year });

/** What a run computed: its policies, with their rates and their fuels, or with the values they change. */
export const computedText = (run: ResultListItem, templates: Template[]): string => policiesText(run.policies, yearsOf(run), templates);

/** The same, piece by piece. */
export const computedValues = (run: ResultListItem, templates: Template[]): string[] => policiesValues(run.policies, yearsOf(run), templates);

export const runTitle = (run: ResultListItem): string =>
  say(run.portfolio_name ?? "") || computedText(run, []) || t.runs.noName;

/** What a run computed, without what its title already says, or null when nothing is left. */
export const notInTitle = (title: string, computed: string): string | null => {
  if (title.includes(computed)) return null;
  return computed.startsWith(`${title} · `) ? computed.slice(title.length + 3) : computed;
};

export const underTitle = (run: ResultListItem, templates: Template[]): string | null =>
  notInTitle(runTitle(run), computedText(run, templates));

export const yearsText = (first: number | null, last: number | null): string => (first === last ? String(first ?? "") : `${first}–${last}`);

const populationText = (run: ResultListItem): string =>
  say(run.population_name ?? run.population_id ?? t.runs.noPopulation);

/** The choices of step 3 that are not the usual ones. */
const choicesOf = (run: ResultListItem): string[] => [
  ...(run.investment_decisions ? [t.runs.purchases] : []),
  ...(run.compare_with === "none"
    ? [t.runs.comparedWith(pointText(run.compare_with, run.policy_names))]
    : []),
];

/** The population, the years simulated, the choices of step 3 and when the run was made. Only its date when it cannot be read. */
export function aboutRun(run: ResultListItem): string {
  if (run.problem) return formatTimestamp(run.timestamp);
  return [
    populationText(run),
    yearsText(run.start_year, run.end_year),
    ...choicesOf(run),
    formatTimestamp(run.timestamp),
    ...(run.keep === "groups" ? [t.runs.onlyGroups] : []),
  ].join(" · ");
}

/** What can tell apart runs of the same name, from the most telling to the surest. */
const DETAILS: ((run: ResultListItem) => string)[] = [
  populationText,
  (run) => yearsText(run.start_year, run.end_year),
  (run) => choicesOf(run).join(", "),
  (run) => formatTimestamp(run.timestamp),
  (run) => formatTimestamp(run.timestamp, "full"),
];

/** A title for each run that no other one has: with what it alone computed, or else with the first detail that differs. */
export function distinctTitles(runs: ResultListItem[], templates: Template[]): string[] {
  const ownValues = (run: ResultListItem) => {
    const others = runs.filter((other) => other !== run && runTitle(other) === runTitle(run));
    return computedValues(run, templates).filter((value) => value !== runTitle(run) && others.some((other) => !computedValues(other, templates).includes(value)));
  };
  const forms = [
    runTitle,
    (run: ResultListItem) => [runTitle(run), ownValues(run).join(" · ")].filter(Boolean).join(t.colon),
    ...DETAILS.map((detail) => (run: ResultListItem) => `${runTitle(run)}${detail(run) && ` (${detail(run)})`}`),
  ];
  const alone = (form: (run: ResultListItem) => string, run: ResultListItem) =>
    runs.filter((other) => form(other) === form(run)).length === 1;
  return runs.map((run) => (forms.find((form) => alone(form, run)) ?? forms[forms.length - 1])(run));
}
