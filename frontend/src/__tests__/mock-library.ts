// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Populations, policies and runs for the tests of the screens. */

import type { Policy, PopulationDetail, PopulationLibraryItem, ResultListItem, Template } from "@/api/types";
import { FUELS } from "@/utils/policies";

/** A population of the library, as the server describes it. */
export function mockPopulation(overrides: Partial<PopulationLibraryItem> = {}): PopulationLibraryItem {
  return {
    id: "made-up-100",
    name: "A hundred made-up households",
    origin: "bundled",
    description: "Invented for the tests.",
    years: [2019],
    rows: 100,
    households: 5_000,
    warnings: [],
    checks_passed: 0,
    checks_total: 0,
    problem: null,
    ...overrides,
  };
}

/** The same with its recipe: one check passes, one fails. */
export function mockPopulationDetail(overrides: Partial<PopulationDetail> = {}): PopulationDetail {
  return {
    ...mockPopulation({ checks_passed: 1, checks_total: 2, warnings: ["The years are mixed."] }),
    sources: [{
      id: "S1",
      title: "Survey of the tests",
      url: "https://example.org/survey",
      file: "https://example.org/survey.csv",
      sha256: "abc123",
      published: "2020-01-02",
      downloaded: "2026-12-30",
      licence: "Open licence (https://example.org/licence)",
    }],
    steps: [{ method: "scale to a total", description: "Gas follows the surface.", seed: null, counts: { rows: 1680 } }],
    assumptions: [
      { name: "km", label: "Diesel cars drive more", value: 1.58, unit: "times", range: "1 to 1.58", source: "S1", assumption: "The same in every tenth." },
      { name: "shares", label: "Fuel by car", value: { petrol: 6.7, diesel: 6.34 }, unit: "litres", range: [6, 6.9], source: null, assumption: null },
      { name: "prices", label: "Prices", value: "the same", unit: "", range: null, source: "S1", assumption: null },
    ],
    checks: [
      { name: "Tax on fuel", obtained: 2.9021, published: 3.13, unit: "bn EUR a year", source: "S1, table 3", tolerance: 0.1, passed: true, explanation: "" },
      { name: "Tax at home", obtained: 1.8848, published: 2.1, unit: "bn EUR a year", source: "S1, part 2", tolerance: 0.1, passed: false, explanation: "Not explained." },
    ],
    ...overrides,
  };
}

/** A carbon tax that the server simulates. */
export function mockTemplate(name: string, overrides: Partial<Template> = {}): Template {
  return {
    id: name.toLowerCase().replaceAll(" ", "-"),
    name,
    type: "carbon_tax",
    description: `About ${name}.`,
    runtime_availability: "live_ready",
    availability_reason: null,
    default_policy: {
      rate_schedule: { "2026": 44.6, "2027": 50, "2028": 55, "2029": 60, "2030": 65, "2031": 70 },
      covered_categories: ["transport_fuel", "heating_fuel", "natural_gas"],
      redistribution_type: "",
    },
    ...overrides,
  };
}

/** A carbon tax with the same rate every year, on every fuel unless some are named. */
export const mockPolicy = (name: string, rate: number, fuels = Object.keys(FUELS)): Policy => ({
  name,
  policy_type: "carbon_tax",
  rate_schedule: { 2026: rate, 2027: rate, 2028: rate, 2029: rate, 2030: rate },
  parameters: { covered_categories: fuels, redistribution_type: "" },
});

export function mockRun(overrides: Partial<ResultListItem> = {}): ResultListItem {
  return {
    run_id: "run-1",
    timestamp: "2026-03-08T00:00:00Z",
    start_year: 2026,
    end_year: 2030,
    row_count: 1000,
    status: "completed",
    data_available: true,
    keep: "households",
    portfolio_name: "My tax",
    policies: [mockPolicy("Carbon tax", 80)],
    population_id: "made-up-100",
    population_name: "A hundred made-up households",
    ...overrides,
  };
}
