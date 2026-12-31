// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What the rules of a policy can name: the columns of a population, the numbers with a name and the groups. */

import { getGroupColumns } from "@/api/runs";
import type { PopulationLibraryItem } from "@/api/types";
import type { ConditionColumn } from "@/components/decisions/useConditionColumns";
import { columnsOf } from "@/components/decisions/useConditionColumns";
import type { Terms } from "@/components/rules/NumberEditor";
import { useAboutPopulation } from "@/hooks/useAboutPopulation";
import { say, t, type Text } from "@/language";
import { COLUMN, groupsOf, NAMED, type Rules, TENTH, YEAR } from "@/utils/rules";
import { columnLabel } from "@/utils/results-kept";

/** The population chosen. Before step 2, the one with the most lines: it describes its households the best. */
export function describedBy(populationId: string, populations: PopulationLibraryItem[]): PopulationLibraryItem | undefined {
  const usable = populations.filter(({ unit, problem }) => unit === "household" && problem === null);
  return populations.find(({ id }) => id === populationId)
    ?? usable.sort((one, other) => (other.rows ?? 0) - (one.rows ?? 0))[0];
}

/** For a word that is the same in both languages, such as the name that a user gave. */
const same = (word: string): Text => ({ en: word, fr: word });

export function useTerms(rules: Rules, populationId: string, years: number[]): { terms: Terms; columns: ConditionColumn[] } {
  const about = useAboutPopulation(populationId, getGroupColumns);
  const { values = [] } = rules;
  const own = Object.entries(groupsOf(rules, years));
  const described = columnsOf(about).filter(({ name }) => name !== TENTH);
  const numbers = (about?.numbers ?? []).filter(({ name }) => name !== TENTH);
  return {
    columns: [
      { name: TENTH, title: t.rules.tenth, values: Array.from({ length: 10 }, (_, i) => ({ value: i + 1, title: String(i + 1) })) },
      ...described,
      ...own.filter(([name]) => name !== YEAR).map(([name, groups]) => ({ name, title: name, values: groups.map((value) => ({ value, title: value })) })),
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
      groups: {
        ...Object.fromEntries((about?.columns ?? []).filter(({ name }) => name !== TENTH).map((column) => [
          column.name,
          { name: column.meaning ?? same(column.name), values: described.find(({ name }) => name === column.name)!.values.map(({ value }) => String(value)), labels: column.labels },
        ])),
        ...Object.fromEntries(own.map(([name, groups]) => [name, { name: same(name), values: groups }])),
      },
    },
  };
}
