// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Shared types, constants, and helpers for ComparisonDashboardScreen sub-components.
 * Extracted from ComparisonDashboardScreen.tsx — Story 18.5, AC-2.
 */

import type { ResultListItem } from "@/api/types";
import { statusVariant } from "@/lib/status-variants";

// ============================================================================
// Constants
// ============================================================================

export const MAX_RUNS = 5;

// ============================================================================
// Helpers
// ============================================================================

export function runLabel(item: ResultListItem): string {
  if (item.portfolio_name) return item.portfolio_name;
  if (item.template_name) return item.template_name;
  return item.run_id.slice(0, 8);
}

// Re-export from consolidated module (Story 27.10, AC-8)
export { statusVariant };

/** Escape a CSV field: quote if it contains commas/quotes/newlines; prefix formula characters. */
export function escapeCsvField(val: unknown): string {
  if (typeof val === "number") return String(val); // -58 is a number, not a formula
  let s = String(val ?? "");
  // Prefix formula-injection characters to prevent spreadsheet formula execution
  if (s.length > 0 && "=+-@\t".includes(s[0])) {
    s = `'${s}`;
  }
  // Wrap in double-quotes if the value contains commas, quotes, or newlines
  if (s.includes(",") || s.includes('"') || s.includes("\n") || s.includes("\r")) {
    s = `"${s.replace(/"/g, '""')}"`;
  }
  return s;
}
