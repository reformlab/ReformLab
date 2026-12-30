// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Numbers, amounts, shares and dates, written the same way everywhere. An unknown value is a dash. */

/** The language of the screen, not the one of the browser: "€44.6", never "€44,6" in an English sentence. */
const LANGUAGE = "en-US";

type Unknown = null | undefined;

interface Decimals {
  /** Number of decimals. Default: 0. */
  decimals?: number;
}

/** 1234.56 → "1,235". */
export function formatNumber(value: number | Unknown, { decimals = 0 }: Decimals = {}): string {
  if (value == null) return "—";
  if (Number.isNaN(value)) return "NaN";
  return new Intl.NumberFormat(LANGUAGE, { minimumFractionDigits: decimals, maximumFractionDigits: decimals }).format(value);
}

/** Format a figure with the decimals of its source, no more. */
export function formatExact(value: number): string {
  return formatNumber(value, { decimals: String(value).split(".")[1]?.length ?? 0 });
}

/** -1234.56 → "-€1,235". */
export function formatCurrency(value: number | Unknown): string {
  if (value == null) return "—";
  return `${value < 0 ? "-" : ""}€${formatNumber(Math.abs(value))}`;
}

/** 0.44 → "44%". */
export function formatPercent(value: number | Unknown, { decimals = 0 }: Decimals = {}): string {
  return value == null ? "—" : `${formatNumber(value * 100, { decimals })}%`;
}

/** "2026-05-13T14:48:00Z" → "May 13, 2026, 02:48 PM", with the seconds when `style` is "full". */
export function formatTimestamp(value: string | Unknown, style: "short" | "full" = "short"): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat(LANGUAGE, {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    ...(style === "full" ? { second: "2-digit" } : {}),
  }).format(date);
}
