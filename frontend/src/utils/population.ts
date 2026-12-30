// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** How a population is described in words. */

import type { PopulationLibraryItem } from "@/api/types";
import { formatExact, formatNumber } from "@/utils/formatters";

/** How many rows, and how many households they stand for. */
export function sizeOf({ rows, households }: Pick<PopulationLibraryItem, "rows" | "households">): string {
  if (rows === null || households === null) return "cannot be used";
  return `${formatNumber(rows)} ${rows === 1 ? "row" : "rows"} for ${formatNumber(households)} households`;
}

/** A value of a recipe, which can be a number, a text, a list or several named values. */
export function valueText(value: unknown): string {
  if (typeof value === "number") return formatExact(value);
  if (Array.isArray(value)) return value.map(valueText).join(" · ");
  if (value !== null && typeof value === "object") {
    return Object.entries(value).map(([name, item]) => `${name}: ${valueText(item)}`).join(" · ");
  }
  return String(value ?? "");
}
