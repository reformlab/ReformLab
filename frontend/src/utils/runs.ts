// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What the screen calls a run: what tax, on whom, which years. Its identifier is only in its details. */

import type { PopulationLibraryItem, ResultListItem, Template } from "@/api/types";
import { formatTimestamp } from "@/utils/formatters";

export function runTitle(run: ResultListItem, templates: Template[]): string {
  // A run started with the API can have the identifier of a template instead of a name
  const template = templates.find(({ id }) => id === run.template_name);
  return run.portfolio_name || template?.name || run.template_name || "Run without a name";
}

export const yearsText = (first: number, last: number): string => (first === last ? String(first) : `${first}–${last}`);

/** The population, the years simulated and when the run was made. */
export function aboutRun(run: ResultListItem, populations: PopulationLibraryItem[]): string {
  const population = populations.find(({ id }) => id === run.population_id)?.name ?? run.population_id;
  return [
    population ?? "Population not recorded",
    yearsText(run.start_year, run.end_year),
    formatTimestamp(run.timestamp),
    ...(run.keep === "groups" ? ["only groups kept"] : []),
  ].join(" · ");
}
