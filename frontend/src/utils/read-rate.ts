// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { t } from "@/language";
import { formatTyped } from "@/utils/formatters";

/**
 * The number a user typed, "44,6", "1 000" and "50 €" included, or what is wrong with it. The same rule in both
 * languages. The sign of another unit is not ignored: 10 % is not 10 €. Only a `signed` amount can be below zero.
 */
export function readRate(text: string, unit: "€" | "%" = "€", signed = false): number | string {
  const typed = text.trim().replace(new RegExp(`^${unit}\\s*|\\s*${unit}$`), "");
  if (!typed) return t.rateProblems.missing;
  if (/^[-−]/.test(typed)) {
    const amount = signed ? readRate(typed.slice(1), unit) : t.rateProblems.negative;
    return typeof amount === "number" ? 0 - amount : amount;
  }
  // "1,208" is above a thousand in English and near one in French, "1.208" the reverse
  if (/^[1-9]\d{0,2}[.,]\d{3}$/.test(typed)) {
    const decimal = formatTyped(Number(typed.replace(",", ".")));
    // With a fourth decimal, "1.2080" can only be read one way
    return t.rateProblems.unclear(typed.replace(/[.,]/, ""), typed.endsWith("0") ? decimal : `${decimal}0`);
  }
  if (!/^(\d+|\d{1,3}(\s\d{3})+)([.,]\d+)?$/.test(typed)) return t.rateProblems.noNumber;
  return Number(typed.replace(/\s/g, "").replace(",", "."));
}
