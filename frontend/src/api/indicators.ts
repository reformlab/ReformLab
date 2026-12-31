// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Indicator computation API functions. */

import { apiFetch } from "./client";
import type {
  EffectsResponse,
  InvestmentResponse,
  SensitivityResponse,
} from "./types";

/** Mean change in household income, by year and tenth of households (0 = all households). */
export async function getEffects(runId: string): Promise<EffectsResponse> {
  return apiFetch<EffectsResponse>("/api/indicators/effects", {
    method: "POST",
    body: JSON.stringify({ run_id: runId }),
  });
}

const ranges = new Map<string, Promise<SensitivityResponse>>();
let lastRange: Promise<unknown> = Promise.resolve();

/**
 * The same policy with each documented alternative to the inputs of the population. It never changes, and can take the
 * server half a minute and a lot of memory: it is asked once for each run, and one run after the other.
 */
export function getSensitivity(runId: string): Promise<SensitivityResponse> {
  const known = ranges.get(runId);
  if (known) return known;
  const range = lastRange.then(() => apiFetch<SensitivityResponse>("/api/indicators/sensitivity", {
    method: "POST",
    body: JSON.stringify({ run_id: runId }),
  }));
  ranges.set(runId, range);
  lastRange = range.catch(() => { ranges.delete(runId); });
  return range;
}

/** Cars and heating systems of households, each year of a run with investment decisions. */
export async function getInvestment(runId: string): Promise<InvestmentResponse> {
  return apiFetch<InvestmentResponse>("/api/indicators/investment", {
    method: "POST",
    body: JSON.stringify({ run_id: runId }),
  });
}
