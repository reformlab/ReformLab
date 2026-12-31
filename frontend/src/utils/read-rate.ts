// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { t } from "@/language";

/** The number a user typed, "44,6" and "1 000" included, or what is wrong with it. The same rule in both languages. */
export function readRate(text: string): number | string {
  const typed = text.trim();
  if (!typed) return t.rateProblems.missing;
  if (/^-/.test(typed)) return t.rateProblems.negative;
  // "1,000" is a thousand in English and one in French
  if (/^\d{1,3},\d{3}$/.test(typed)) return t.rateProblems.unclear;
  if (!/^(\d+|\d{1,3}(\s\d{3})+)([.,]\d+)?$/.test(typed)) return t.rateProblems.noNumber;
  return Number(typed.replace(/\s/g, "").replace(",", "."));
}
