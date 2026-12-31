// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What the rules of a policy can name: the columns of a population, the numbers with a name and the groups. */

import { getGroupColumns } from "@/api/runs";
import type { GroupColumnsResponse, PopulationLibraryItem } from "@/api/types";
import type { Terms } from "@/components/rules/NumberEditor";
import { useAboutPopulation } from "@/hooks/useAboutPopulation";
import { say, t } from "@/language";
import { type Column, columnsOf } from "@/utils/columns";
import { COLUMN, groupsOf, NAMED, type Rules, TENTH, YEAR } from "@/utils/rules";
import { columnLabel } from "@/utils/results-kept";

/** The population chosen. Before step 2, the one with the most lines: it describes its households the best. */
export function describedBy(populationId: string, populations: PopulationLibraryItem[]): PopulationLibraryItem | undefined {
  const usable = populations.filter(({ unit, problem }) => unit === "household" && problem === null);
  return populations.find(({ id }) => id === populationId)
    ?? usable.sort((one, other) => (other.rows ?? 0) - (one.rows ?? 0))[0];
}

export function useTerms(rules: Rules, populationId: string, years: number[]): { about: GroupColumnsResponse | null; terms: Terms; columns: Column[] } {
  const about = useAboutPopulation(populationId, getGroupColumns);
  const { values = [] } = rules;
  const own = Object.entries(groupsOf(rules, years)).map(([name, groups]): Column =>
    ({ name, title: name === YEAR ? t.rules.year : name, values: groups.map((value) => ({ value, title: value })) }));
  const described = columnsOf(about).filter(({ name }) => name !== TENTH);
  const numbers = (about?.numbers ?? []).filter(({ name }) => name !== TENTH);
  return {
    about,
    columns: [
      { name: TENTH, title: t.rules.tenth, values: Array.from({ length: 10 }, (_, i) => ({ value: i + 1, title: String(i + 1) })) },
      ...described,
      ...own.filter(({ name }) => name !== YEAR),
    ],
    terms: {
      numbers: [
        ...values.map(({ name, label }) => ({ key: NAMED + name, name: say(label ?? name), group: t.rules.named })),
        ...numbers.map((column) => ({
          key: COLUMN + column.name,
          name: columnLabel(column) + (column.unit ? ` (${say(column.unit)})` : ""),
          group: t.rules.columns,
        })),
        ...[{ name: TENTH, title: t.rules.tenth }, { name: YEAR, title: t.rules.year }].map(({ name, title }) => ({ key: COLUMN + name, name: title, group: t.rules.columns })),
      ],
      groups: [...described, ...own],
    },
  };
}
