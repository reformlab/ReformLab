// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What a run keeps, in words, with the space it takes. */

import type { GroupColumn, GroupColumnsResponse } from "@/api/types";
import type { EngineConfig } from "@/types/workspace";
import { formatNumber } from "@/utils/formatters";

/** The server refuses more. */
export const MAX_COLUMNS = 3;

/** Bytes on disk for one household and one year: 21 to 46 measured, as the amounts differ more or less. */
const PER_HOUSEHOLD = [20, 50] as const;
/** For one group and one year, more than any file measured. */
const PER_GROUP = 200;

/** The meaning of a column, or its name when nothing else is known. */
export const columnLabel = ({ name, meaning }: GroupColumn): string => meaning || name;

/** Columns chosen for another population, which this one does not have. */
export function missingColumns(chosen: string[], about: GroupColumnsResponse): string[] {
  return chosen.filter((name) => !about.columns.some((column) => column.name === name));
}

/** Rows that a run keeps each year: at most one per tenth and combination of values. */
export function groupsPerYear(chosen: string[], about: GroupColumnsResponse): number {
  const values = about.columns.filter(({ name }) => chosen.includes(name)).map((column) => column.values.length);
  return Math.min(about.rows, values.reduce((product, n) => product * n, 10));
}

function fileSize(bytes: number): string {
  if (bytes < 1e6) return "less than 1 MB";
  const [amount, unit] = bytes < 1e9 ? [bytes / 1e6, "MB"] : [bytes / 1e9, "GB"];
  return `${formatNumber(Number(amount.toPrecision(2)), { decimals: amount < 10 ? 1 : 0 })} ${unit}`;
}

export function householdsSize(rows: number, years: number): string {
  const [low, high] = PER_HOUSEHOLD.map((bytes) => fileSize(rows * years * bytes));
  return low === high ? `${low} on disk` : `about ${low} to ${high} on disk`;
}

export function groupsSize(groups: number, years: number): string {
  const size = fileSize(groups * years * PER_GROUP);
  return `${size.startsWith("less") ? size : `less than ${size}`} on disk`;
}

/** Why the households of a run cannot be exported. */
export const NO_HOUSEHOLDS =
  "This run only kept its results by group. To export the households, run it again and keep every household.";

/** What a scenario keeps, for its summary. */
export function keptText({ keep, groupBy = [] }: EngineConfig): string {
  return keep === "groups" ? `Groups only: ${["tenth", ...groupBy].join(", ")}` : "Every household";
}
