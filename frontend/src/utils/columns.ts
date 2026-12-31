// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The columns that tell one household from another: for a condition, or for an amount that is not the same for all. */

import type { Decision, GroupColumnsResponse } from "@/api/types";
import { say, t } from "@/language";
import { wordOf } from "@/utils/decisions";
import { labelOf } from "@/utils/population";
import { columnLabel } from "@/utils/results-kept";
import { type Draft, ownColumns } from "@/utils/written-decision";

/** A column, and its values. */
export interface Column {
  name: string;
  title: string;
  values: { value: unknown; title: string }[];
}

const sortedBy = <Value,>(order: string[], values: Value[]): Value[] =>
  [...values].sort((one, other) => order.indexOf(String(one)) - order.indexOf(String(other)));

/** What a population says of its households: the answer of `getGroupColumns`, none while it is unknown. */
export const columnsOf = (about: GroupColumnsResponse | null): Column[] => (about?.columns ?? []).map((column) => ({
  name: column.name,
  title: columnLabel(column),
  // In the order of the population: "under 30 m²" comes before "30 to 39 m²"
  values: sortedBy(Object.keys(column.labels), column.values.filter((value) => value !== null)).map((value) => ({ value, title: labelOf(column.labels, value) })),
}));

/** What decisions fill: what households chose. */
export function filledBy(decisions: Decision[]): Column[] {
  const filled = decisions.flatMap(({ name, words, written }) => ownColumns(written as Draft).map((column): Column => {
    const { start = {}, options = [] } = written as Draft;
    return {
      name: column,
      title: t.editor.follows(say(name)),
      values: [...new Set([start[column], ...options.flatMap(({ sets }) => sets?.[column] ?? [])])].map((value) => ({ value, title: wordOf(String(value), words) })),
    };
  }));
  return filled.filter(({ name }, i) => filled.findIndex((other) => other.name === name) === i); // a copy fills the same column
}

/** The classes that a decision makes of households, such as those under an income ceiling. */
export const classesOf = ({ classes, words }: Pick<Decision, "classes" | "words">): Column[] =>
  Object.entries(classes).map(([name, groups]) => ({ name, title: wordOf(name, words), values: groups.map((value) => ({ value, title: wordOf(value, words) })) }));
