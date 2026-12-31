// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The columns that a condition of a decision can use. */

import { getGroupColumns } from "@/api/runs";
import type { Decision, GroupColumnsResponse } from "@/api/types";
import { useAboutPopulation } from "@/hooks/useAboutPopulation";
import { say, t } from "@/language";
import { wordOf } from "@/utils/decisions";
import { labelOf } from "@/utils/population";
import { columnLabel } from "@/utils/results-kept";
import { type Draft, ownColumns } from "@/utils/written-decision";

/** A column that a condition can use, and its values. */
export interface ConditionColumn {
  name: string;
  title: string;
  values: { value: unknown; title: string }[];
}

const sortedBy = <Value,>(order: string[], values: Value[]): Value[] =>
  [...values].sort((one, other) => order.indexOf(String(one)) - order.indexOf(String(other)));

/** What the other decisions fill, then what a population says of its households. */
export function useConditionColumns(others: Decision[], populationId: string): ConditionColumn[] {
  const about = useAboutPopulation(populationId, getGroupColumns);
  const filled = others.flatMap(({ name, words, written }) => ownColumns(written as Draft).map((column): ConditionColumn => {
    const { start = {}, options = [] } = written as Draft;
    return {
      name: column,
      title: t.editor.follows(say(name)),
      values: [...new Set([start[column], ...options.flatMap(({ sets }) => sets?.[column] ?? [])])].map((value) => ({ value, title: wordOf(String(value), words) })),
    };
  }));
  return [
    ...filled.filter(({ name }, i) => filled.findIndex((other) => other.name === name) === i), // a copy fills the same column
    ...columnsOf(about),
  ];
}

/** What a population says of its households, as columns that a condition can use. */
export const columnsOf = (about: GroupColumnsResponse | null): ConditionColumn[] => (about?.columns ?? []).map((column) => ({
  name: column.name,
  title: columnLabel(column),
  // In the order of the population: "under 30 m²" comes before "30 to 39 m²"
  values: sortedBy(Object.keys(column.labels), column.values.filter((value) => value !== null)).map((value) => ({ value, title: labelOf(column.labels, value) })),
}));
