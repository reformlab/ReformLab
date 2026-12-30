// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Indicator computation API functions. */

import { apiFetch } from "./client";
import type {
  EffectsResponse,
  GroupEffectsResponse,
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

/** Mean change in household income, by year and value of a column. */
export async function getEffectsByColumn(runId: string, column: string): Promise<GroupEffectsResponse> {
  return apiFetch<GroupEffectsResponse>("/api/indicators/effects", {
    method: "POST",
    body: JSON.stringify({ run_id: runId, group_by: column }),
  });
}

/** The same policy with each documented alternative to the inputs of the population. */
export async function getSensitivity(runId: string): Promise<SensitivityResponse> {
  return apiFetch<SensitivityResponse>("/api/indicators/sensitivity", {
    method: "POST",
    body: JSON.stringify({ run_id: runId }),
  });
}

/** Cars and heating systems of households, each year of a run with investment decisions. */
export async function getInvestment(runId: string): Promise<InvestmentResponse> {
  return apiFetch<InvestmentResponse>("/api/indicators/investment", {
    method: "POST",
    body: JSON.stringify({ run_id: runId }),
  });
}
