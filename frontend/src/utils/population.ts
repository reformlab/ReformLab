// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** How a population is described in words. */

import type { Labels, PopulationLibraryItem, RecipeAssumption, RecipeFigure } from "@/api/types";
import { say, t } from "@/language";
import { formatExact, formatNumber, formatTyped } from "@/utils/formatters";

/** How many rows, and how many households or tax households they stand for. */
export function sizeOf({ rows, households, unit }: Pick<PopulationLibraryItem, "rows" | "households" | "unit">): string {
  if (rows === null || households === null) return t.populations.noUse;
  return t.populations.size(formatNumber(rows), rows === 1, formatNumber(households), t.units[unit]);
}

export const figuresText = (figures: RecipeFigure[]): string =>
  figures.map(({ label, value }) => `${say(label)}${t.colon}${typeof value === "number" ? formatExact(value) : value}`).join(" · ");

/** A value of a recipe: a number, a text, a list or several named values. */
export function valueText(value: RecipeAssumption["value"]): string {
  if (typeof value === "number") return formatExact(value);
  if (!Array.isArray(value)) return say(value);
  return value.every((item) => typeof item === "number") ? value.map(formatExact).join(" · ") : figuresText(value);
}

/** 624.9998779 → 625: six figures are enough to read a table, and whole numbers keep all of theirs. */
const readable = (value: number): number => Number(value.toPrecision(Math.max(6, String(Math.trunc(value)).length)));

/** A value of a column in words, when the population gives them, or as it is in the file. */
export function labelOf(labels: Labels | undefined, value: unknown): string {
  const label = labels?.[String(value)];
  if (label) return say(label);
  return typeof value === "number" ? formatTyped(readable(value)) : String(value);
}
