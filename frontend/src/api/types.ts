// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** TypeScript interfaces matching the backend Pydantic response models. */

// ============================================================================
// Request types
// ============================================================================

// Story 24.1 / AC-1: Runtime availability literal type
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
  // Story 23.1 / AC-3: Optional runtime mode (defaults to "live" on backend)
  runtime_mode?: "live" | "replay";
  compare_with?: ComparisonPoint;
  investment_decisions?: boolean;
}

/** What the effects of a run are compared with: the carbon tax in force, or none. */
export type ComparisonPoint = "current_law" | "no_carbon_tax";

export interface MemoryCheckRequest {
  template_name: string;
  policy?: Record<string, unknown>;
  start_year: number;
  end_year: number;
  population_id?: string | null;
}

export interface IndicatorRequest {
  run_id: string;
  income_field?: string;
  by_year?: boolean;
}

export interface ExportRequest {
  run_id: string;
}

export interface CreateScenarioRequest {
  name: string;
  policy_type: string;
  policy: Record<string, unknown>;
  start_year: number;
  end_year: number;
  description?: string;
  baseline_ref?: string | null;
}

export interface CloneRequest {
  new_name: string;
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
  // Story 23.1 / AC-4: Runtime mode of the executed run
  runtime_mode?: "live" | "replay";
}

export interface MemoryCheckResponse {
  should_warn: boolean;
  estimated_gb: number;
  available_gb: number;
  message: string;
}

export interface IndicatorResponse {
  indicator_type: string;
  data: Record<string, unknown[]>;
  metadata: Record<string, unknown>;
  warnings: string[];
  excluded_count: number;
}

/** One entry per year and tenth of income; tenth 0 stands for all households. */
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

export interface ScenarioResponse {
  name: string;
  policy_type: string;
  description: string;
  version: string;
  policy: Record<string, unknown>;
  year_schedule: Record<string, number>;
  baseline_ref?: string | null;
}

export interface TemplateListItem {
  id: string;
  name: string;
  type: string;
  parameter_count: number;
  description: string;
  parameter_groups: string[];
  is_custom: boolean;
  // Story 24.1 / AC-1: Runtime availability metadata
  runtime_availability: RuntimeAvailability;
  availability_reason: string | null;
  // Story 25.1 / Task 2.2: Category ID for grouping and filtering
  category_id?: string;
}

// Story 25.1 / Task 2.1: Category type for API responses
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

// Story 25.3: Blank policy creation types for from-scratch flow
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

export interface PopulationItem {
  id: string;
  name: string;
  households: number;
  source: string;
  year: number;
}

export interface ErrorResponse {
  error: string;
  what: string;
  why: string;
  fix: string;
  status_code: number;
}

export type IndicatorType = "distributional" | "geographic" | "welfare" | "fiscal";

// ============================================================================
// Data fusion types — Story 17.1
// ============================================================================

export interface DataSourceItem {
  id: string;
  provider: string;
  name: string;
  description: string;
  variable_count: number;
  record_count: number | null;
  source_url: string;
  // Story 21.2 / AC5, AC6: Evidence classification fields for data fusion sources
  origin: "open-official" | "synthetic-public";
  access_mode: "bundled" | "fetched";
  trust_status:
    | "production-safe"
    | "exploratory"
    | "demo-only"
    | "validation-pending"
    | "not-for-public-inference";
  data_class: "structural";
}

export interface ColumnInfo {
  name: string;
  type: string;
  description: string;
}

export interface DataSourceDetail extends DataSourceItem {
  columns: ColumnInfo[];
}

export interface MergeMethodParam {
  name: string;
  type: string;
  description: string;
  required: boolean;
}

export interface MergeMethodInfo {
  id: string;
  name: string;
  what_it_does: string;
  assumption: string;
  when_appropriate: string;
  tradeoff: string;
  parameters: MergeMethodParam[];
}

export interface IPFConstraintRequest {
  dimension: string;
  targets: Record<string, number>;
}

export interface GenerationRequest {
  sources: Array<{ provider: string; dataset_id: string }>;
  merge_method: string;
  seed: number;
  ipf_constraints?: IPFConstraintRequest[];
  strata_columns?: string[];
}

export interface StepLogItem {
  step_index: number;
  step_type: string;
  label: string;
  input_labels: string[];
  output_rows: number;
  output_columns: string[];
  method_name: string | null;
  duration_ms: number;
}

export interface AssumptionRecordItem {
  step_index: number;
  step_label: string;
  method: string;
  description: string;
}

export interface MarginalResultResponse {
  dimension: string;
  passed: boolean;
  max_deviation: number;
  tolerance: number;
  observed: Record<string, number>;
  expected: Record<string, number>;
  deviations: Record<string, number>;
}

export interface ValidationResultResponse {
  all_passed: boolean;
  total_constraints: number;
  failed_count: number;
  marginal_results: MarginalResultResponse[];
}

export interface PopulationSummary {
  record_count: number;
  column_count: number;
  columns: string[];
}

export interface GenerationResult {
  success: boolean;
  summary: PopulationSummary;
  step_log: StepLogItem[];
  assumption_chain: AssumptionRecordItem[];
  validation_result: ValidationResultResponse | null;
  /** The server keeps the population: it is in the library under this ID */
  population_id: string;
  /** Columns it lacks to simulate a carbon tax */
  missing_columns: string[];
}

// ============================================================================
// Editable parameter groups — Story 25.4
// ============================================================================

export interface EditableParameterGroup {
  id: string;
  name: string;
  parameterIds: string[];
}

// ============================================================================
// Portfolio types — Story 17.2
// ============================================================================

export interface PortfolioPolicyRequest {
  name: string;
  policy_type: string;
  rate_schedule: Record<string, number>;
  exemptions: string[];
  thresholds: number[];
  covered_categories: string[];
  extra_params: Record<string, unknown>;
  // Story 25.3: Optional fields for from-scratch policies
  category_id?: string;
  parameter_groups?: string[];
  // Story 25.4: Editable parameter groups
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
  // Story 25.3: Optional category_id for from-scratch policies
  category_id?: string;
  // Story 25.3: Optional parameter_groups for from-scratch policies
  parameter_groups?: string[];
  // Story 25.4: Editable parameter groups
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
 * Story 27.11: Moved from PortfolioCompositionPanel to api/types for
 * type system unification and to resolve circular import risks.
 */
export interface CompositionEntry
  extends Omit<PortfolioPolicyItem, "policy_type" | "rate_schedule"> {
  /** Set for saved and from-scratch policies; otherwise read from the template. */
  policy_type?: string;
  /** Unique instance ID for duplicate policy support (Story 25.2) */
  instanceId: string;
  /** Template ID for template-instantiated policies (empty for from-scratch) */
  templateId: string;
  /** Year-indexed rate schedule; keys are year strings for JSON wire format. */
  rateSchedule: Record<string, number>;
  /** Editable parameter groups (Story 25.4) */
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
// Result types — Story 17.3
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
  indicators: Record<string, unknown> | null;
  columns: string[] | null;
  column_count: number | null;
  // Story 21.6 / AC6: Exogenous series fields for comparison dimension
  exogenous_series_hash?: string | null;
  exogenous_series_names?: string[] | null;
  // Story 23.1 / AC-4: Runtime mode from manifest
  runtime_mode?: "live" | "replay";
}

// ============================================================================
// Multi-run comparison types — Story 17.4
// ============================================================================

export interface PortfolioComparisonRequest {
  run_ids: string[];
  baseline_run_id?: string | null;
  indicator_types?: string[];
  include_welfare?: boolean;
  include_deltas?: boolean;
  include_pct_deltas?: boolean;
}

export interface ComparisonData {
  columns: string[];
  data: Record<string, unknown[]>;
}

export interface CrossMetricItem {
  criterion: string;
  best_portfolio: string;
  value: number;
  all_values: Record<string, number>;
}

export interface PortfolioComparisonResponse {
  comparisons: Record<string, ComparisonData>;
  cross_metrics: CrossMetricItem[];
  portfolio_labels: string[];
  metadata: Record<string, unknown>;
  warnings: string[];
}

// ============================================================================
// Population explorer types — Story 20.4
// ============================================================================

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

export interface ColumnProfileBoolean {
  type: "boolean";
  count: number;
  nulls: number;
  null_pct: number;
  true_count: number;
  false_count: number;
}

export type ColumnProfile = ColumnProfileNumeric | ColumnProfileCategorical | ColumnProfileBoolean;

export interface PopulationProfileResponse {
  id: string;
  /** `profile` counts the rows; `households` the households they stand for, when the file says it. */
  columns: Array<{ name: string; profile: ColumnProfile; households?: ColumnProfile | null }>;
  /** Why only the rows are counted, when households cannot be. */
  why_rows?: string | null;
}

export type CountOf = "rows" | "households";

export interface PopulationCrosstabResponse {
  col_a: string;
  col_b: string;
  data: Array<Record<string, unknown>>;
  truncated: boolean;
}

export interface PopulationUploadResponse {
  id: string;
  name: string;
  row_count: number;
  column_count: number;
  matched_columns: string[];
  unrecognized_columns: string[];
  missing_required: string[];
  valid: boolean;
}

export interface PopulationLibraryItem extends PopulationItem {
  // Legacy field preserved for UI behavior (edit/delete button visibility)
  origin: "built-in" | "generated" | "uploaded";
  // Story 21.2 / AC1, AC2: New canonical fields for evidence governance
  canonical_origin: "open-official" | "synthetic-public";
  access_mode: "bundled" | "fetched";
  trust_status:
    | "production-safe"
    | "exploratory"
    | "demo-only"
    | "validation-pending"
    | "not-for-public-inference";
  column_count: number;
  created_date: string | null;
  /** What a population merged on screen assumes, one sentence per merge, with the rows left out. */
  merge_assumptions?: string[];
  // Story 21.4 / AC5: Computed field for easier UI filtering
  is_synthetic?: boolean;
}

// ============================================================================
// Execution matrix types — Story 20.6
// ============================================================================

export type ExecutionStatus = "NOT_EXECUTED" | "QUEUED" | "RUNNING" | "COMPLETED" | "FAILED";

export interface ExecutionMatrixCell {
  scenarioId: string;
  populationId: string;
  status: ExecutionStatus;
  runId?: string;
  error?: string;
  startedAt?: string;
  finishedAt?: string;
}

// ============================================================================
// Population comparison types — Story 21.4
// ============================================================================

export interface NumericColumnComparison {
  column_name: string;
  observed_mean: number;
  synthetic_mean: number;
  relative_diff_pct: number;
  observed_median: number;
  synthetic_median: number;
  observed_std: number;
  synthetic_std: number;
  observed_p10: number;
  synthetic_p10: number;
  observed_p50: number;
  synthetic_p50: number;
  observed_p90: number;
  synthetic_p90: number;
}

export interface PopulationComparisonResponse {
  observed_asset_id: string;
  synthetic_asset_id: string;
  row_counts: {
    observed: number;
    synthetic: number;
  };
  column_counts: {
    observed: number;
    synthetic: number;
  };
  common_numeric_columns: string[];
  numeric_comparison: Record<string, NumericColumnComparison>;
  trust_labels: {
    observed: {
      origin: string;
      access_mode: string;
      trust_status: string;
    };
    synthetic: {
      origin: string;
      access_mode: string;
      trust_status: string;
    };
  };
}
