// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** TypeScript interfaces matching the backend Pydantic response models. */

// ============================================================================
// Request types
// ============================================================================

/** A run of these policies. `portfolio_name` is what the results call them. */
export interface RunRequest {
  portfolio_name: string;
  policies: PortfolioPolicyRequest[];
  start_year: number;
  end_year: number;
  population_id: string;
  compare_with: ComparisonPoint;
  investment_decisions: boolean;
  keep: Keep;
  /** Columns of the population, three at most, that group the results besides the tenth. */
  group_by: string[];
}

/** What a run saves: every household, or only its results by group. */
export type Keep = "households" | "groups";

/** What the effects of a run are compared with: the carbon tax in force, or none. */
export type ComparisonPoint = "current_law" | "no_carbon_tax";

export type MemoryCheckRequest = Pick<RunRequest, "start_year" | "end_year" | "population_id">;

// ============================================================================
// Response types
// ============================================================================

export interface LoginResponse {
  token: string;
}

export interface RunResponse {
  run_id: string;
}

/** A column that can group results. `meaning` is empty when only its name is known. */
export interface GroupColumn {
  name: string;
  meaning: string;
}

/** The columns of a population that can group the results of a run. */
export interface GroupColumnsResponse {
  rows: number;
  /** `null` among the values stands for households without one. */
  columns: (GroupColumn & { values: (string | number | boolean | null)[] })[];
}

export interface MemoryCheckResponse {
  should_warn: boolean;
  message: string;
}

/** What sorts households into tenths: income by consumption unit, or income alone. */
export type TenthsBy = "standard_of_living" | "income";

/** One entry per year and tenth of households; tenth 0 stands for all households. */
export interface EffectsResponse {
  data: {
    year: number[];
    decile: number[];
    households: number[];
    mean_income: number[];
    mean_effect: number[];
    revenue: (number | null)[];
    /** What the State gains compared with the starting point. */
    budget: number[];
  };
  metadata: {
    population_name: string | null;
    population_years: number[];
    weighted: boolean;
    compared_with: ComparisonPoint;
    /** EUR per tonne of CO2; null when the run is not compared with current law. */
    current_law_rate: number | null;
    /** Whether households buy cars and heating systems during the run. */
    investment_decisions: boolean;
    tenths_by: TenthsBy;
    keep: Keep;
    group_columns: GroupColumn[];
  };
}

/** One entry per year and value of a column, which has the name of this column. */
export interface GroupEffectsResponse {
  data: Record<string, (string | number | boolean | null)[]> & {
    year: number[];
    households: number[];
    mean_income: number[];
    mean_effect: number[];
  };
}

export type Equipment = "electric_cars" | "gas_homes" | "oil_homes";

/** Shares in %, one entry per year and equipment. `lowest` and `highest` are for the policies. */
export interface InvestmentResponse {
  data: {
    equipment: Equipment[];
    year: number[];
    policies: number[];
    current_law: number[];
    lowest: number[];
    highest: number[];
  } & Record<`policies_d${number}` | `current_law_d${number}`, number[]>;
  metadata: { current_law_rate: number; assumptions: string[] };
}

/** A value behind what households buy: one for all, one per tenth, or one per year. */
export interface InvestmentParameter {
  name: string;
  role: string; // What the value is for, in words
  label: string;
  unit: string;
  value: number | number[] | Record<string, number>;
  source: string;
  assumption: string | null;
  tested_range: [number, number] | null;
}

export interface InvestmentDecisions {
  available: boolean;
  why: string | null;
  first_year: number | null;
  parameters: InvestmentParameter[];
  assumptions: string[];
}

/** One entry per year and variant, with the columns `mean_effect_d0` to `mean_effect_d10`. */
export interface SensitivityResponse {
  data: {
    year: number[];
    variant: string[];
    label: string[];
    source: string[];
    revenue: number[];
    budget: number[];
  } & Record<`mean_effect_d${number}`, number[]>;
  metadata: { population_id: string | null };
}

/** A policy shipped with the server, with its parameters. */
export interface Template {
  id: string;
  name: string;
  type: string;
  description: string;
  runtime_availability: "live_ready" | "live_unavailable";
  /** Why a run cannot simulate it. */
  availability_reason: string | null;
  default_policy: { rate_schedule: Record<string, number> } & Record<string, unknown>;
}

export interface ErrorResponse {
  error: string;
  what: string;
  why: string;
  fix: string;
  status_code: number;
}

// ============================================================================
// Portfolio types
// ============================================================================

export interface PortfolioPolicyRequest {
  name: string;
  policy_type: string;
  rate_schedule: Record<string, number>;
  exemptions: Record<string, unknown>[];
  thresholds: Record<string, unknown>[];
  covered_categories: string[];
  extra_params: Record<string, unknown>;
}

/** What a saved set holds, besides its name. */
export interface PortfolioContent {
  description: string;
  policies: PortfolioPolicyRequest[];
}

/** Policies that apply to the same thing in the same years, in words: their amounts add up. */
export interface PolicyOverlap {
  policy_indices: number[];
  description: string;
}

/** A policy, as a saved set gives it and as the scenario keeps it. */
export interface Policy {
  name: string;
  policy_type: string;
  /** EUR per tonne of CO2, by year. */
  rate_schedule: Record<string, number>;
  parameters: Record<string, unknown>;
}

export interface PortfolioListItem {
  name: string;
  description: string;
  policy_count: number;
}

export interface PortfolioDetailResponse extends PortfolioListItem {
  policies: Policy[];
}

// ============================================================================
// Result types
// ============================================================================

export interface ResultListItem {
  run_id: string;
  timestamp: string;
  start_year: number;
  end_year: number;
  row_count: number;
  status: string;
  data_available: boolean;
  keep: Keep;
  portfolio_name: string | null; // what the screen called the policies
  /** As they were computed, whatever the name says. */
  policies: Policy[];
  population_id: string | null;
  population_name: string | null;
}

export interface ResultDetailResponse extends ResultListItem {
  /** Whether households bought cars and heating systems; null for a run that did not record it. */
  investment_decisions: boolean | null;
  manifest_id: string;
  adapter_version: string;
  started_at: string;
  finished_at: string;
  columns: string[] | null;
  column_count: number | null;
}

// ============================================================================
// Population explorer types
// ============================================================================

export interface ColumnInfo {
  name: string;
  type: string;
  /** What the simulation reads in it, with its unit; empty for any other column. */
  description: string;
}

export interface PopulationPreviewResponse {
  id: string;
  name: string;
  rows: Record<string, unknown>[];
  columns: ColumnInfo[];
  total_rows: number;
}

export interface ColumnProfileNumeric {
  type: "numeric";
  count: number;
  nulls: number;
  null_pct: number;
  min: number;
  max: number;
  mean: number;
  median: number;
  std: number;
  percentiles: Record<string, number>;
  histogram_buckets: Array<{ bin_start: number; bin_end: number; count: number }>;
}

export interface ColumnProfileCategorical {
  type: "categorical";
  count: number;
  nulls: number;
  null_pct: number;
  cardinality: number;
  value_counts: Array<{ value: string; count: number }>;
}

export type ColumnProfile = ColumnProfileNumeric | ColumnProfileCategorical;

export interface PopulationProfileResponse {
  id: string;
  /** `profile` counts the rows; `households` the households they stand for, except for the weight itself. */
  columns: Array<{ name: string; profile: ColumnProfile; households: ColumnProfile | null }>;
}

export type CountOf = "rows" | "households";

export interface PopulationCrosstabResponse {
  col_a: string;
  col_b: string;
  data: Array<Record<string, unknown>>;
  truncated: boolean;
}

/** A population of the library. One that cannot be used gives its `problem`, and no rows. */
export interface PopulationLibraryItem {
  id: string;
  name: string;
  origin: "bundled" | "uploaded";
  description: string;
  years: number[];
  rows: number | null;
  /** What the rows stand for: the sum of their weights. */
  households: number | null;
  warnings: string[];
  checks_passed: number;
  checks_total: number;
  problem: { what: string; why: string; fix: string } | null;
}

export interface RecipeSource {
  id: string;
  title: string;
  url: string;
  file: string | null;
  sha256: string | null;
  published: string | null;
  downloaded: string | null;
  licence: string | null;
}

export interface RecipeStep {
  method: string;
  description: string;
  seed: number | null;
  counts: Record<string, unknown> | null;
}

export interface RecipeAssumption {
  name: string;
  label: string;
  value: unknown;
  unit: string;
  range: unknown;
  source: string | null;
  /** Why it had to be supposed, when no source gives it. */
  assumption: string | null;
}

export interface RecipeCheck {
  name: string;
  obtained: number;
  published: number;
  unit: string;
  source: string;
  /** Largest gap accepted, as a share of the published figure. */
  tolerance: number | null;
  passed: boolean;
  explanation: string;
}

/** A population and how it was made. A table that a user uploaded only has warnings. */
export interface PopulationDetail extends PopulationLibraryItem {
  sources: RecipeSource[];
  steps: RecipeStep[];
  assumptions: RecipeAssumption[];
  checks: RecipeCheck[];
}

/** A column that the simulation reads in a table. */
export interface TableColumn {
  name: string;
  label: string;
  unit: string;
  rule: string;
  required: boolean;
  energy: boolean;
}
