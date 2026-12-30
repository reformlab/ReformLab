// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Populations, policies and runs for the tests of the screens. */

import type { Policy, PopulationDetail, PopulationLibraryItem, ResultListItem, Template } from "@/api/types";
import type { Text } from "@/language";
import { FUELS } from "@/utils/policies";

/** A text of the server in both languages. */
export const text = (en: string, fr = `${en} [fr]`): Text => ({ en, fr });

/** A population of the library, as the server describes it. */
export function mockPopulation(overrides: Partial<PopulationLibraryItem> = {}): PopulationLibraryItem {
  return {
    id: "made-up-100",
    name: "A hundred made-up households",
    origin: "bundled",
    description: text("Invented for the tests."),
    years: [2019],
    rows: 100,
    households: 5_000,
    unit: "household",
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
    ...mockPopulation({ checks_passed: 1, checks_total: 2, warnings: [text("The years are mixed.")] }),
    sources: [{
      id: "S1",
      title: text("Survey of the tests"),
      url: "https://example.org/survey",
      file: "https://example.org/survey.csv",
      sha256: "abc123",
      published: "2020-01-02",
      downloaded: "2026-12-30",
      licence: text("Open licence (https://example.org/licence)"),
    }],
    steps: [{ method: text("scale to a total"), description: text("Gas follows the surface."), seed: null, counts: [{ label: text("rows"), value: 1680 }, { label: text("SHA-256"), value: "9fb8" }] }],
    assumptions: [
      { name: "km", label: text("Diesel cars drive more"), value: 1.58, unit: text("times"), range: text("1 to 1.58"), source: text("S1"), assumption: text("The same in every tenth.") },
      {
        name: "shares", label: text("Fuel by car"), unit: text("litres"), range: text("6 to 6.9"), source: null, assumption: null,
        value: [{ label: text("petrol"), value: 6.7 }, { label: text("diesel"), value: 6.34 }],
      },
      { name: "prices", label: text("Prices"), value: text("the same"), unit: null, range: text("higher prices"), source: text("S1"), assumption: null },
    ],
    checks: [
      { name: text("Tax on fuel"), obtained: 2.9021, published: 3.13, unit: text("bn EUR a year"), source: text("S1, table 3"), tolerance: 0.1, passed: true, explanation: null },
      { name: text("Tax at home"), obtained: 1.8848, published: 2.1, unit: text("bn EUR a year"), source: text("S1, part 2"), tolerance: 0.1, passed: false, explanation: text("Not explained.") },
    ],
    values: {},
    ...overrides,
  };
}

/** A carbon tax that the server simulates. */
export function mockTemplate(name: string, overrides: Partial<Template> = {}): Template {
  return {
    id: name.toLowerCase().replaceAll(" ", "-"),
    name: text(name),
    type: "carbon_tax",
    description: text(`About ${name}.`),
    runtime_availability: "live_ready",
    availability_reason: null,
    default_policy: {
      rate_schedule: { "2026": 44.6, "2027": 50, "2028": 55, "2029": 60, "2030": 65, "2031": 70 },
      covered_categories: ["transport_fuel", "heating_fuel", "natural_gas"],
      redistribution_type: "",
    },
    parameters: [],
    start_year: 2026,
    end_year: 2031,
    ...overrides,
  };
}

/** The cut of the income tax that the server simulates, with two of the values that a user can change. */
export function mockTaxReform(): Template {
  const share = text("share");
  const euros = text("€ per part", "€ par part");
  const one = { group: text("Scale", "Barème"), source: "Law, https://example.org/law" };
  return mockTemplate("Cut of 2020", {
    type: "tax_benefit",
    start_year: 2019,
    end_year: 2019,
    default_policy: { rate_schedule: {}, changes: { first_rate: 0.11 }, source: "Law of 2020, https://example.org/cut" },
    parameters: [
      { ...one, name: "first_threshold", label: text("First threshold", "Premier seuil"), unit: euros, percent: false, in_force: 10_064, lowest: 0, highest: 50_000 },
      { ...one, name: "first_rate", label: text("First rate", "Premier taux"), unit: share, percent: true, in_force: 0.14, lowest: 0, highest: 1 },
    ],
  });
}

/** A carbon tax with the same rate every year, on every fuel unless some are named. */
export const mockPolicy = (name: string, rate: number, fuels: readonly string[] = FUELS): Policy => ({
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
    investment_decisions: false,
    compare_with: "current_law",
    ...overrides,
  };
}
