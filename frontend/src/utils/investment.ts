// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Whether a scenario can simulate what households buy. */

import type { InvestmentDecisions } from "@/api/types";

/** Why investment decisions cannot be simulated, or null when they can. */
export function whyNoInvestment(description: InvestmentDecisions, startYear: number): string | null {
  if (!description.available) return description.why ?? "This population does not describe cars and heating systems.";
  if (description.first_year !== null && startYear < description.first_year) {
    return `Investment decisions start in ${description.first_year} at the earliest: change the start year, or turn them off.`;
  }
  return null;
}
