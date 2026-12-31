// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Effects of made-up runs with two tenths, for the comparison tests. */

import { text } from "@/__tests__/mock-library";
import type { EffectsResponse, SensitivityResponse, StartingPoint, TenthsBy } from "@/api/types";

interface RunFigures {
  years?: number[];
  population?: string;
  comparedWith?: StartingPoint;
  policyTypes?: string[];
  weighted?: boolean;
  purchases?: boolean;
  tenthsBy?: TenthsBy;
  /** Mean effect on the lowest and on the highest tenth, unchanged inputs then the survey ones. */
  effects: { central: [number, number]; survey: [number, number] };
  revenue: { central: number; survey: number };
}

/** Twenty households: what they gain on average, the State loses twenty times. */
const budgetOf = ([low, high]: [number, number]) => -10 * (low + high);

export function effectsOf({
  years = [2026], population = "fr-deciles-2017", comparedWith = "current_law", policyTypes = ["carbon_tax"], weighted = true, purchases = false,
  tenthsBy = "income", effects, revenue,
}: RunFigures): EffectsResponse {
  const [low, high] = effects.central;
  const each = <T>(values: T[]) => years.flatMap(() => values);
  return {
    data: {
      year: years.flatMap((year) => [year, year, year]),
      decile: each([0, 1, 10]),
      households: each([20, 10, 10]),
      mean_income: each([30_000, 20_000, 40_000]),
      mean_effect: each([(low + high) / 2, low, high]),
      winners: each([10, 10, 0]),
      losers: each([10, 0, 10]),
      mean_gain: each([high, high, null]),
      mean_loss: each([low, null, low]),
      revenue: each([1, 1, 1].map(() => (policyTypes.includes("carbon_tax") ? revenue.central : null))),
      spending: each([null, null, null]),
      budget: each([1, 1, 1].map(() => budgetOf(effects.central))),
      ...(policyTypes.includes("energy_voucher") ? { entitled: each([20, 20, 0]) } : {}),
    },
    metadata: {
      population_name: population,
      population_years: [2017],
      weighted,
      unit: comparedWith === "law_before" ? "tax_household" : "household",
      official_cost: null,
      family_benefits: null,
      policy_types: comparedWith === "law_before" ? ["tax_benefit"] : policyTypes,
      policy_names: policyTypes.map((type) => type.replace("_", " ")),
      payments: [],
      law_names: policyTypes.map((type) => `the ${type.replace("_", " ")} of today`),
      compared_with: comparedWith,
      energy_voucher: null,
      current_law_rate: comparedWith === "current_law" && policyTypes.includes("carbon_tax") ? 44.6 : null,
      investment_decisions: purchases,
      aid_paid_by: {},
      tenths_by: tenthsBy,
      keep: "households",
      group_columns: [],
    },
  };
}

export function sensitivityOf({ years = [2026], population = "fr-deciles-2017", effects, revenue }: RunFigures): SensitivityResponse {
  const both = years.flatMap(() => [0, 1]);
  const pick = <T,>(values: [T, T]) => both.map((i) => values[i]);
  return {
    data: {
      year: years.flatMap((year) => [year, year]),
      variant: pick(["central", "survey"]),
      label: pick([text("Inputs unchanged"), text("Energy use as declared")]),
      source: pick([text("population file"), text("S1")]),
      revenue: pick([revenue.central, revenue.survey]),
      budget: pick([budgetOf(effects.central), budgetOf(effects.survey)]),
      spending: pick([null, null]),
      entitled_households: pick([null, null]),
      // The server gives every tenth, with 0 for those without households.
      ...Object.fromEntries([2, 3, 4, 5, 6, 7, 8, 9].map((tenth) => [`mean_effect_d${tenth}`, both.map(() => 0)])),
      mean_effect_d0: pick([(effects.central[0] + effects.central[1]) / 2, (effects.survey[0] + effects.survey[1]) / 2]),
      mean_effect_d1: pick([effects.central[0], effects.survey[0]]),
      mean_effect_d10: pick([effects.central[1], effects.survey[1]]),
    },
    metadata: { population_id: population },
  };
}
