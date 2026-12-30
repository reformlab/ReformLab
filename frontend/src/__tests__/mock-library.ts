// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Populations and policies for the tests of the screens. */

import type { PopulationDetail, PopulationLibraryItem } from "@/api/types";
import type { Template } from "@/types/library";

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

export const mockTemplates: Template[] = [
  {
    id: "carbon-tax-flat",
    name: "Carbon Tax \u2014 Flat Rate",
    type: "carbon_tax",
    parameterCount: 8,
    description: "Flat carbon tax rate applied uniformly across all households",
    parameterGroups: ["Tax Rates", "Thresholds"],
    // Runtime availability metadata
    runtime_availability: "live_ready",
    availability_reason: null,
  },
  {
    id: "carbon-tax-progressive",
    name: "Carbon Tax \u2014 Progressive",
    type: "carbon_tax",
    parameterCount: 12,
    description: "Progressive rate by income decile with exemptions",
    parameterGroups: ["Tax Rates", "Thresholds"],
    runtime_availability: "live_ready",
    availability_reason: null,
  },
  {
    id: "carbon-tax-flat-lump-sum-dividend",
    name: "Carbon Tax \u2014 With Dividend",
    type: "carbon_tax",
    parameterCount: 10,
    description: "Flat tax with equal per-capita dividend redistribution",
    parameterGroups: ["Tax Rates", "Thresholds", "Redistribution"],
    runtime_availability: "live_ready",
    availability_reason: null,
  },
  {
    id: "subsidy-energy",
    name: "Energy Efficiency Subsidy",
    type: "subsidy",
    parameterCount: 6,
    description: "Means-tested energy efficiency subsidy for low-income households",
    parameterGroups: ["Redistribution", "Thresholds"],
    runtime_availability: "live_ready",
    availability_reason: null,
  },
  {
    id: "feebate-vehicle",
    name: "Vehicle Feebate",
    type: "feebate",
    parameterCount: 9,
    description: "Fee on high-emission, rebate on low-emission vehicles",
    parameterGroups: ["Redistribution", "Thresholds"],
    runtime_availability: "live_ready",
    availability_reason: null,
  },
  // Non-regression — rebate template for TYPE_LABELS/TYPE_COLORS coverage
  {
    id: "rebate-energy",
    name: "Energy Rebate",
    type: "rebate",
    parameterCount: 6,
    description: "Direct rebate for energy-efficient purchases and renovations",
    parameterGroups: ["Redistribution", "Thresholds"],
    runtime_availability: "live_ready",
    availability_reason: null,
  },
  // Surfaced pack templates - Vehicle Malus
  {
    id: "vehicle-malus-flat-rate",
    name: "Vehicle Malus \u2014 Flat Rate",
    type: "vehicle_malus",
    parameterCount: 4,
    description: "Flat-rate malus for vehicles exceeding CO2 emissions threshold",
    parameterGroups: ["emission_threshold", "malus_rate_per_gkm", "rate_schedule", "threshold_schedule"],
    runtime_availability: "live_ready",
    availability_reason: null,
  },
  {
    id: "vehicle-malus-french-2026",
    name: "Vehicle Malus \u2014 French 2026 System",
    type: "vehicle_malus",
    parameterCount: 5,
    description: "Tiered malus system following French 2026 emission bands",
    parameterGroups: ["emission_bands", "malus_schedule", "exemption_categories"],
    runtime_availability: "live_ready",
    availability_reason: null,
  },
  // Surfaced pack templates - Energy Poverty Aid
  {
    id: "energy-poverty-cheque-energie",
    name: "Energy Poverty Aid \u2014 Cheque \u00c9nergie",
    type: "energy_poverty_aid",
    parameterCount: 4,
    description: "Flat energy voucher for eligible households based on income ceiling",
    parameterGroups: ["income_ceiling", "rate_schedule", "eligible_categories"],
    runtime_availability: "live_ready",
    availability_reason: null,
  },
  {
    id: "energy-poverty-generous",
    name: "Energy Poverty Aid \u2014 Generous",
    type: "energy_poverty_aid",
    parameterCount: 5,
    description: "Enhanced aid with higher income ceiling and household size multiplier",
    parameterGroups: ["income_ceiling", "rate_schedule", "eligible_categories", "household_size_multiplier"],
    runtime_availability: "live_ready",
    availability_reason: null,
  },
];
