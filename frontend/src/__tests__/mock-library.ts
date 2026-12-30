// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Populations, policies and data sources for the tests of the screens. */

import type { DataSource, MergeMethod, Population, Template } from "@/types/library";

export const mockPopulations: Population[] = [
  {
    id: "quick-test-population",
    name: "Quick Test Population",
    households: 100,
    source: "Built-in demo data",
    year: 2026,
  },
  {
    id: "fr-synthetic-2024",
    name: "France Synthetic 2024",
    households: 100_000,
    source: "INSEE marginals",
    year: 2024,
  },
  {
    id: "fr-synthetic-2023",
    name: "France Synthetic 2023",
    households: 100_000,
    source: "INSEE marginals",
    year: 2023,
  },
  {
    id: "eu-silc-2022",
    name: "EU-SILC France Extract 2022",
    households: 50_000,
    source: "Eurostat EU-SILC",
    year: 2022,
  },
];

export const mockTemplates: Template[] = [
  {
    id: "carbon-tax-flat",
    name: "Carbon Tax \u2014 Flat Rate",
    type: "carbon_tax",
    parameterCount: 8,
    description: "Flat carbon tax rate applied uniformly across all households",
    parameterGroups: ["Tax Rates", "Thresholds"],
    // Story 24.4: Runtime availability metadata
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
  // Story 24.4: Non-regression — rebate template for TYPE_LABELS/TYPE_COLORS coverage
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
  // Story 24.4: Surfaced pack templates - Vehicle Malus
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
  // Story 24.4: Surfaced pack templates - Energy Poverty Aid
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

export const mockDataSources: Record<string, DataSource[]> = {
  insee: [
    {
      id: "filosofi_2021_commune",
      provider: "insee",
      name: "Filosofi 2021 Commune",
      description: "Filosofi 2021 commune-level income data (deciles D1-D9, median, poverty rate)",
      variable_count: 13,
      record_count: null,
      source_url: "https://www.insee.fr/fr/statistiques/6036907",
    },
    {
      id: "filosofi_2021_iris_declared",
      provider: "insee",
      name: "Filosofi 2021 IRIS Declared",
      description: "Filosofi 2021 IRIS-level declared income (quartiles/deciles)",
      variable_count: 14,
      record_count: null,
      source_url: "https://www.insee.fr/fr/statistiques/6036907",
    },
    {
      id: "filosofi_2021_iris_disposable",
      provider: "insee",
      name: "Filosofi 2021 IRIS Disposable",
      description: "Filosofi 2021 IRIS-level disposable income (quartiles/deciles)",
      variable_count: 14,
      record_count: null,
      source_url: "https://www.insee.fr/fr/statistiques/6036907",
    },
  ],
  eurostat: [
    {
      id: "ilc_di01",
      provider: "eurostat",
      name: "ILC DI01 Income Distribution",
      description: "Income distribution by quantile (EU-SILC deciles D1-D10, shares/EUR)",
      variable_count: 8,
      record_count: null,
      source_url: "https://ec.europa.eu/eurostat/databrowser/view/ilc_di01",
    },
    {
      id: "nrg_d_hhq",
      provider: "eurostat",
      name: "NRG D HHQ Energy Consumption",
      description: "Disaggregated final energy consumption in households",
      variable_count: 8,
      record_count: null,
      source_url: "https://ec.europa.eu/eurostat/databrowser/view/nrg_d_hhq",
    },
  ],
  ademe: [
    {
      id: "base_carbone",
      provider: "ademe",
      name: "Base Carbone",
      description: "Base Carbone V23.6 emission factors (CSV from data.gouv.fr)",
      variable_count: 15,
      record_count: null,
      source_url: "https://www.data.gouv.fr/fr/datasets/base-carbone-v23-6/",
    },
  ],
  sdes: [
    {
      id: "vehicle_fleet",
      provider: "sdes",
      name: "Vehicle Fleet",
      description:
        "Vehicle fleet composition by fuel type, age, Crit'Air, region (communal-level data from data.gouv.fr)",
      variable_count: 8,
      record_count: null,
      source_url: "https://www.data.gouv.fr/fr/datasets/parc-de-vehicules-en-circulation/",
    },
  ],
};

export const mockMergeMethods: MergeMethod[] = [
  {
    id: "uniform",
    name: "Uniform Distribution",
    what_it_does:
      "Matches each household from one source to a randomly chosen household from another source, with equal probability.",
    assumption:
      "Variables in the two sources are statistically independent — knowing a household's income tells you nothing about their vehicle type.",
    when_appropriate:
      "Quick baseline when no better information is available about correlations between sources.",
    tradeoff:
      "Fast and simple, but may produce unrealistic combinations (e.g., low-income household paired with luxury vehicle).",
    parameters: [
      {
        name: "seed",
        type: "int",
        description: "Random seed for deterministic results (default: 42)",
        required: false,
      },
    ],
  },
  {
    id: "conditional",
    name: "Conditional Sampling",
    what_it_does:
      "Groups households by a shared variable (e.g., income bracket), then matches randomly only within the same group.",
    assumption:
      "Given the grouping variable, remaining variables are independent — within the same income bracket, vehicle and heating choices are uncorrelated.",
    when_appropriate:
      "You know that some variable (like income or region) correlates with variables in both sources.",
    tradeoff:
      "Preserves known correlations through the grouping variable, but assumes independence within groups.",
    parameters: [
      {
        name: "seed",
        type: "int",
        description: "Random seed for deterministic results (default: 42)",
        required: false,
      },
      {
        name: "strata_columns",
        type: "list[str]",
        description: "Shared column names to use for stratification",
        required: false,
      },
    ],
  },
];
