// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * Numbers, amounts, shares and dates, written the same way everywhere, in the language of the screen and not in the
 * one of the browser. An unknown value is a dash.
 */

import { t } from "@/language";

type Unknown = null | undefined;

interface Decimals {
  /** Number of decimals. Default: 0. */
  decimals?: number;
}

/** 1234.56 → "1,235" or "1 235". */
export function formatNumber(value: number | Unknown, { decimals = 0 }: Decimals = {}): string {
  if (value == null) return "—";
  if (Number.isNaN(value)) return "NaN";
  const written = Math.abs(value) < 0.5 * 10 ** -decimals ? 0 : value; // never "-0"
  return new Intl.NumberFormat(t.locale, { minimumFractionDigits: decimals, maximumFractionDigits: decimals }).format(written);
}

/** Format a figure with the decimals of its source, no more. */
export function formatExact(value: number): string {
  return formatNumber(value, { decimals: String(value).split(".")[1]?.length ?? 0 });
}

/** As a person types it: 1044.6 → "1044.6" or "1044,6". */
export const formatTyped = (value: number): string => String(value).replace(".", t.decimalSign);

/** -1234.56 → "-€1,235" or "-1 235 €". */
export function formatCurrency(value: number | Unknown, { decimals = 0 }: Decimals = {}): string {
  if (value == null) return "—";
  return `${value <= -0.5 * 10 ** -decimals ? "-" : ""}${t.euros(formatNumber(Math.abs(value), { decimals }))}`;
}

/** 44.6 → "€44.6" or "44,6 €": the rate of a tax, with its own decimals. */
export const formatRate = (value: number): string => t.euros(formatExact(value));

/** An amount for a whole country: 5.2e9 → "€5.2 bn" or "5,2 Md€", 107e6 → "€107 M", 2.4e6 → "€2.4 M", 792624 → "€790,000". */
export function formatTotal(value: number, decimals = 1): string {
  const size = Math.abs(value);
  if (size < 1e6) return formatCurrency(Number(value.toPrecision(2)));
  const few = size < 9.95e6 && Math.round(size / 1e5) % 10 !== 0;
  const total = size < 1e9 ? t.euros(formatNumber(size / 1e6, { decimals: few ? 1 : 0 }), "M") : t.euros(formatNumber(size / 1e9, { decimals }), "bn");
  return `${value < 0 ? "-" : ""}${total}`;
}

/** A mark on the axis of such amounts, with its own decimals: 1.5e9 → "€1.5 bn", 1e9 → "€1 bn", 2.5e6 → "€2.5 M". */
export function formatMark(value: number): string {
  const size = Math.abs(value);
  if (size < 1e6) return formatCurrency(value);
  const exact = (unit: number) => formatExact(Number((size / unit).toPrecision(6)));
  return `${value < 0 ? "-" : ""}${size < 1e9 ? t.euros(exact(1e6), "M") : t.euros(exact(1e9), "bn")}`;
}

/** 17942540 → "17.9 million" or "17,9 millions", 82394 → "82,000": how many, no more precisely than it is known. */
export const formatCount = (value: number): string =>
  (value >= 1e6 ? t.millions(formatNumber(value / 1e6, { decimals: 1 })) : formatNumber(Number(value.toPrecision(2))));

/** 0.4525 → 45.25, and back: a computer would find 45.24999. */
export const toPercent = (share: number): number => Number((share * 100).toPrecision(12));
export const fromPercent = (percent: number): number => Number((percent / 100).toPrecision(12));

/** 0.44 → "44%" or "44 %". */
export function formatPercent(value: number | Unknown, { decimals = 0 }: Decimals = {}): string {
  return value == null ? "—" : t.percent(formatNumber(value * 100, { decimals }));
}

/** Below a million, only the order of magnitude is worth saying. */
export function formatFileSize(bytes: number): string {
  if (bytes < 1e6) return t.kept.lessThan(t.fileSize("1", "M"));
  const [amount, scale] = bytes < 1e9 ? [bytes / 1e6, "M" as const] : [bytes / 1e9, "G" as const];
  return t.fileSize(formatNumber(Number(amount.toPrecision(2)), { decimals: amount < 10 ? 1 : 0 }), scale);
}

/** "2026-05-13", "2026-05" or "2026" as a source gives it → "May 13, 2026", "May 2026", "2026". Other words stay. */
export function formatDate(value: string): string {
  if (!/^\d{4}-\d{2}(-\d{2})?$/.test(value)) return value;
  const day = value.length > "2026-05".length ? "numeric" : undefined;
  return new Intl.DateTimeFormat(t.locale, { year: "numeric", month: "long", day, timeZone: "UTC" }).format(new Date(value));
}

/** "2026-05-13T14:48:00Z" → "May 13, 2026, 02:48 PM", with the seconds when `style` is "full". */
export function formatTimestamp(value: string | Unknown, style: "short" | "full" = "short"): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat(t.locale, {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    ...(style === "full" ? { second: "2-digit" } : {}),
  }).format(date);
}
