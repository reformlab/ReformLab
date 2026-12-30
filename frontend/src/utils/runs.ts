// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What the screen calls a run. Everything is read in the run: the scenario or the library may have changed since. */

import type { ResultListItem } from "@/api/types";
import { formatTimestamp } from "@/utils/formatters";
import { policiesText } from "@/utils/policies";

/** What a run computed: its policies, with their rates and their fuels. */
export const computedText = (run: ResultListItem): string =>
  policiesText(run.policies, { startYear: run.start_year, endYear: run.end_year });

export const runTitle = (run: ResultListItem): string => run.portfolio_name || computedText(run) || "Run without a name";

/** What a run computed, when its title does not already say it. */
export const underTitle = (run: ResultListItem): string | null => {
  const computed = computedText(run);
  return computed && computed !== runTitle(run) ? computed : null;
};

export const yearsText = (first: number, last: number): string => (first === last ? String(first) : `${first}–${last}`);

/** The population, the years simulated and when the run was made. */
export function aboutRun(run: ResultListItem): string {
  return [
    run.population_name ?? run.population_id ?? "Population not recorded",
    yearsText(run.start_year, run.end_year),
    formatTimestamp(run.timestamp),
    ...(run.keep === "groups" ? ["only groups kept"] : []),
  ].join(" · ");
}

/** A title for each run that no other one has: with what it computed, or else with when it was made. */
export function distinctTitles(runs: ResultListItem[]): string[] {
  const forms = [runTitle, (run: ResultListItem) => [runTitle(run), underTitle(run)].filter(Boolean).join(": ")];
  return runs.map((run) => {
    const alone = forms.find((form) => runs.filter((other) => form(other) === form(run)).length === 1);
    return alone ? alone(run) : `${runTitle(run)} (${formatTimestamp(run.timestamp)})`;
  });
}
