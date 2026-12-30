// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The number a user typed, "44,6" and "1 000" included, or what is wrong with it. */
export function readRate(text: string): number | string {
  const typed = text.trim();
  if (!typed) return "Value required";
  if (/^-/.test(typed)) return "Must be 0 or more";
  // "1,000" is a thousand in English and one in French
  if (/^\d{1,3},\d{3}$/.test(typed)) return "Unclear: write 1000 for a thousand, 1.0 for one";
  if (!/^(\d+|\d{1,3}(\s\d{3})+)([.,]\d+)?$/.test(typed)) return "Must be a number";
  return Number(typed.replace(/\s/g, "").replace(",", "."));
}
