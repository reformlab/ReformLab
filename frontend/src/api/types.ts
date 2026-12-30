// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** TypeScript interfaces matching the backend Pydantic response models. */

// ============================================================================
// Request types
// ============================================================================

// Runtime availability literal type
export type RuntimeAvailability = "live_ready" | "live_unavailable";

export interface RunRequest {
  // Either a policy set or a single template. The set is the saved one of that name, unless its
  // policies are given.
  portfolio_name?: string;
  policies?: PortfolioPolicyRequest[];
  template_name?: string;
  policy?: Record<string, unknown>;
  start_year: number;
  end_year: number;
  population_id?: string | null;
  seed?: number | null;
  baseline_id?: string | null;
  compare_with?: ComparisonPoint;
  investment_decisions?: boolean;
  keep?: Keep;
  /** Columns of the population, three at most, that group the results besides the tenth. */
  group_by?: string[];
}

/** What a run saves: every household, or only its results by group. */
export type Keep = "households" | "groups";

/** What the effects of a run are compared with: the carbon tax in force, or none. */
export type ComparisonPoint = "current_law" | "no_carbon_tax";

export interface MemoryCheckRequest {
  template_name: string;
  policy?: Record<string, unknown>;
  start_year: number;
  end_year: number;
  population_id?: string | null;
}

// ============================================================================
// Response types
// ============================================================================

export interface LoginResponse {
  token: string;
}

export interface RunResponse {
  run_id: string;
  success: boolean;
  scenario_id: string;
  years: number[];
  row_count: number;
  manifest_id: string;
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
  estimated_gb: number;
  available_gb: number;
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

export interface TemplateListItem {
  id: string;
  name: string;
  type: string;
  parameter_count: number;
  description: string;
  parameter_groups: string[];
  // Runtime availability metadata
  runtime_availability: RuntimeAvailability;
  availability_reason: string | null;
  // Category ID for grouping and filtering
  category_id?: string;
}

// Category type for API responses
export interface Category {
  id: string;
  label: string;
  columns: string[];
  compatible_types: string[];
  formula_explanation: string;
  description: string;
}

export interface TemplateDetailResponse extends TemplateListItem {
  default_policy: Record<string, unknown>;
}

// Blank policy creation types for from-scratch flow
export interface CreateBlankPolicyRequest {
  policy_type: "tax" | "subsidy" | "transfer"; // lowercase
  category_id: string;
}

export interface BlankPolicyResponse {
  name: string; // Auto-generated: "{Type} — {Category}"
  policy_type: "tax" | "subsidy" | "transfer";
  category_id: string;
  parameters: Record<string, unknown>; // Placeholder parameters with defaults
  parameter_groups: string[]; // Default groups based on type
  rate_schedule: Record<string, number>; // Empty year-indexed schedule
}

export interface ErrorResponse {
  error: string;
  what: string;
  why: string;
  fix: string;
  status_code: number;
}

// ============================================================================
// Editable parameter groups
// ============================================================================

export interface EditableParameterGroup {
  id: string;
  name: string;
  parameterIds: string[];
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
  // Optional fields for from-scratch policies
  category_id?: string;
  parameter_groups?: string[];
  // Editable parameter groups
  editable_parameter_groups?: EditableParameterGroup[];
}

export interface CreatePortfolioRequest {
  name: string;
  description?: string;
  policies: PortfolioPolicyRequest[];
}

export interface UpdatePortfolioRequest {
  description?: string;
  policies: PortfolioPolicyRequest[];
}

export interface ClonePortfolioRequest {
  new_name: string;
}

/** Two policies that apply to the same thing in the same years: their amounts add up. */
export interface PolicyOverlap {
  policy_indices: number[];
  years: number[];
  categories: string[];
  description: string;
}

export interface ValidatePortfolioRequest {
  policies: PortfolioPolicyRequest[];
}

export interface ValidatePortfolioResponse {
  overlaps: PolicyOverlap[];
}

export interface PortfolioPolicyItem {
  name: string;
  policy_type: string;
  rate_schedule: Record<string, number>;
  parameters: Record<string, unknown>;
  // Optional category_id for from-scratch policies
  category_id?: string;
  // Optional parameter_groups for from-scratch policies
  parameter_groups?: string[];
  // Editable parameter groups
  editable_parameter_groups?: EditableParameterGroup[];
}

/**
 * Composition entry extends portfolio policy with UI-only fields.
 *
 * This is the UI composition layer over PortfolioPolicyItem. It includes
 * additional fields needed for the portfolio composition panel, such as
 * instanceId for duplicate policy support and templateId for template
 * association.
 *
 * Moved from PortfolioCompositionPanel to api/types for
 * type system unification and to resolve circular import risks.
 */
export interface CompositionEntry
  extends Omit<PortfolioPolicyItem, "policy_type" | "rate_schedule"> {
  /** Set for saved and from-scratch policies; otherwise read from the template. */
  policy_type?: string;
  /** Unique instance ID for duplicate policy support */
  instanceId: string;
  /** Template ID for template-instantiated policies (empty for from-scratch) */
  templateId: string;
  /** Year-indexed rate schedule; keys are year strings for JSON wire format. */
  rateSchedule: Record<string, number>;
  /** Editable parameter groups */
  editableParameterGroups?: EditableParameterGroup[];
}

export interface PortfolioDetailResponse {
  name: string;
  description: string;
  version_id: string;
  policies: PortfolioPolicyItem[];
  policy_count: number;
}

export interface PortfolioListItem {
  name: string;
  description: string;
  version_id: string;
  policy_count: number;
}

// ============================================================================
// Result types
// ============================================================================

export interface ResultListItem {
  run_id: string;
  timestamp: string;
  run_kind: string;              // "scenario" | "portfolio"
  start_year: number;
  end_year: number;
  row_count: number;
  status: string;
  data_available: boolean;
  keep: Keep;
  template_name: string | null;  // scenario runs only
  policy_type: string | null;    // scenario runs only
  portfolio_name: string | null; // portfolio runs only
}

export interface ResultDetailResponse extends ResultListItem {
  population_id: string | null;
  seed: number | null;
  manifest_id: string;
  scenario_id: string;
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
