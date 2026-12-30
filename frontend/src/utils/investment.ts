// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Whether a scenario can simulate what households buy. */

import type { InvestmentDecisions } from "@/api/types";
import { say, t } from "@/language";

/** Why investment decisions cannot be simulated, or null when they can. */
export function whyNoInvestment(description: InvestmentDecisions, startYear: number): string | null {
  if (!description.available) return description.why ? say(description.why) : t.whyNoRun.noPurchases;
  if (description.first_year !== null && startYear < description.first_year) return t.whyNoRun.purchasesFrom(description.first_year);
  return null;
}
