// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What a run keeps, in words, with the space it takes. */

import type { GroupColumn, GroupColumnsResponse } from "@/api/types";
import { say, t } from "@/language";
import { formatFileSize } from "@/utils/formatters";

/** The server refuses more. */
export const MAX_COLUMNS = 3;

/** Bytes on disk for one household and one year: 21 to 46 measured, as the amounts differ more or less. */
const PER_HOUSEHOLD = [20, 50] as const;
/** For one group and one year, more than any file measured. */
const PER_GROUP = 200;

/** The meaning of a column, or its name when nothing else is known. */
export const columnLabel = ({ name, meaning }: Pick<GroupColumn, "name" | "meaning">): string => (meaning ? say(meaning) : name);

/** Columns chosen for another population, which this one does not have. */
export function missingColumns(chosen: string[], about: GroupColumnsResponse): string[] {
  return chosen.filter((name) => !about.columns.some((column) => column.name === name));
}

/** Rows that a run keeps each year: at most one per tenth and combination of values. */
export function groupsPerYear(chosen: string[], about: GroupColumnsResponse): number {
  const values = about.columns.filter(({ name }) => chosen.includes(name)).map((column) => column.values.length);
  return Math.min(about.rows, values.reduce((product, n) => product * n, 10));
}

export function householdsSize(rows: number, years: number): string {
  const [low, high] = PER_HOUSEHOLD.map((bytes) => formatFileSize(rows * years * bytes));
  return t.kept.onDisk(low === high ? low : t.kept.about(low, high));
}

export function groupsSize(groups: number, years: number): string {
  const bytes = groups * years * PER_GROUP;
  return t.kept.onDisk(bytes < 1e6 ? formatFileSize(bytes) : t.kept.lessThan(formatFileSize(bytes)));
}
