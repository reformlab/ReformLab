// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The columns that a condition of a decision can use. */

import { getGroupColumns } from "@/api/runs";
import type { Decision } from "@/api/types";
import { useAppState } from "@/contexts/AppContext";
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

/** What the other decisions fill, then what the population says of its households. */
export function useConditionColumns(others: Decision[]): ConditionColumn[] {
  const { scenario } = useAppState();
  const about = useAboutPopulation(scenario.populationId, getGroupColumns);
  return [
    ...others.flatMap(({ name, words, written }) => ownColumns(written as Draft).map((column): ConditionColumn => {
      const { start = {}, options = [] } = written as Draft;
      return {
        name: column,
        title: t.editor.follows(say(name)),
        values: [...new Set([start[column], ...options.flatMap(({ sets }) => sets?.[column] ?? [])])].map((value) => ({ value, title: wordOf(String(value), words) })),
      };
    })),
    ...(about?.columns ?? []).map((column): ConditionColumn => ({
      name: column.name,
      title: columnLabel(column),
      values: column.values.filter((value) => value !== null).map((value) => ({ value, title: labelOf(column.labels, value) })),
    })),
  ];
}
