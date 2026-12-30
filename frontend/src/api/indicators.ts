// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Indicator computation API functions. */

import { apiFetch } from "./client";
import type {
  EffectsResponse,
  IndicatorRequest,
  IndicatorResponse,
  IndicatorType,
  InvestmentResponse,
  PortfolioComparisonRequest,
  PortfolioComparisonResponse,
  SensitivityResponse,
} from "./types";

/** Mean change in household income, by year and tenth of income (0 = all households). */
export async function getEffects(runId: string): Promise<EffectsResponse> {
  return apiFetch<EffectsResponse>("/api/indicators/effects", {
    method: "POST",
    body: JSON.stringify({ run_id: runId }),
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

/** Compute an indicator from a cached simulation result. */
export async function getIndicators(
  type: IndicatorType,
  request: IndicatorRequest,
): Promise<IndicatorResponse> {
  return apiFetch<IndicatorResponse>(`/api/indicators/${type}`, {
    method: "POST",
    body: JSON.stringify(request),
  });
}

/** Compare multiple portfolio simulation runs side-by-side. */
export async function comparePortfolios(
  request: PortfolioComparisonRequest,
): Promise<PortfolioComparisonResponse> {
  return apiFetch<PortfolioComparisonResponse>("/api/comparison/portfolios", {
    method: "POST",
    body: JSON.stringify(request),
  });
}
