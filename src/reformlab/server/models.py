# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Pydantic v2 request/response models for the ReformLab API.

All HTTP serialization models live here. Domain layer uses frozen dataclasses;
the server layer creates parallel Pydantic models for wire format translation.
"""

from __future__ import annotations

import math
import re
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator, model_validator

# Story 21.2 / AC7: Import canonical evidence literal types from reformlab.data
from reformlab.data import (  # type: ignore[attr-defined]
    DataAssetAccessMode,
    DataAssetOrigin,
    DataAssetTrustStatus,
)
from reformlab.templates.carbon_tax.current_law import ComparisonPoint

# Story 24.1 / AC-1: Runtime availability literal type
RuntimeAvailability = Literal["live_ready", "live_unavailable"]

_SAFE_IDENTIFIER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
_MIN_RUN_YEAR = 1900
_MAX_RUN_YEAR = 2100


def _validate_safe_identifier(value: str | None, field_name: str) -> str | None:
    """Reject empty or path-like identifiers before they reach filesystem-backed stores."""
    if value is None:
        return None
    if not _SAFE_IDENTIFIER_RE.fullmatch(value) or ".." in value:
        raise ValueError(
            f"{field_name} must contain only letters, digits, dots, underscores, "
            "or hyphens, and must not contain path traversal segments"
        )
    return value

# ---------------------------------------------------------------------------
# Request models
# ---------------------------------------------------------------------------


class LoginRequest(BaseModel):
    password: str


class RunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")  # A field that would be ignored is refused instead

    template_name: str | None = None
    policy: dict[str, Any] = {}
    start_year: int = 2026  # first year of the shipped carbon taxes
    end_year: int = 2031
    population_id: str | None = None
    seed: int | None = None
    baseline_id: str | None = None
    portfolio_name: str | None = None  # set for portfolio runs
    # The policies as composed on screen, saved or not. portfolio_name is then only their name.
    policies: list[PortfolioPolicyRequest] | None = None
    policy_type: str | None = None  # for metadata recording
    exogenous_series: list[str] | None = None  # Story 21.6 / AC2: exogenous series names for scenario
    # Story 23.1 / AC-1, AC-2: Runtime mode with live default
    runtime_mode: Literal["live", "replay"] = "live"
    # Story 28.1 / AC-6: Technology set for investment decisions
    technology_set: dict[str, Any] | None = None
    # What the effects are compared with. Replayed outputs have no comparison.
    compare_with: ComparisonPoint = "current_law"

    @field_validator("population_id")
    @classmethod
    def _validate_population_id(cls, value: str | None) -> str | None:
        return _validate_safe_identifier(value, "population_id")

    @field_validator("policy")
    @classmethod
    def _validate_rates(cls, value: dict[str, Any]) -> dict[str, Any]:
        rates = value.get("rate_schedule")
        for year, rate in (rates.items() if isinstance(rates, dict) else ()):
            if isinstance(rate, bool) or not isinstance(rate, int | float) or not math.isfinite(rate):
                raise ValueError(f"the rate for {year} must be a number (0 for no tax), got {rate!r}")
        return value

    @field_validator("start_year", "end_year")
    @classmethod
    def _validate_run_year_bounds(cls, value: int) -> int:
        if value < _MIN_RUN_YEAR or value > _MAX_RUN_YEAR:
            raise ValueError(
                f"year must be between {_MIN_RUN_YEAR} and {_MAX_RUN_YEAR}"
            )
        return value

    @model_validator(mode="after")
    def _validate_run_year_order(self) -> Self:
        if self.start_year > self.end_year:
            raise ValueError("start_year must be less than or equal to end_year")
        return self


class MemoryCheckRequest(BaseModel):
    template_name: str
    policy: dict[str, Any] = {}
    start_year: int
    end_year: int
    population_id: str | None = None


class IndicatorRequest(BaseModel):
    run_id: str
    income_field: str = "income"
    by_year: bool = False


class ComparisonRequest(BaseModel):
    baseline_run_id: str
    reform_run_id: str
    welfare_field: str = "disposable_income"
    threshold: float = 0.0


class ExportRequest(BaseModel):
    run_id: str

    @field_validator("run_id")
    @classmethod
    def _validate_run_id(cls, value: str) -> str:
        validated = _validate_safe_identifier(value, "run_id")
        assert validated is not None
        return validated


class CreateScenarioRequest(BaseModel):
    name: str
    policy_type: str | None = None  # carbon_tax | subsidy | rebate | feebate
    policy: dict[str, Any]
    start_year: int
    end_year: int
    description: str = ""
    baseline_ref: str | None = None


class CloneRequest(BaseModel):
    new_name: str


# ---------------------------------------------------------------------------
# Response models
# ---------------------------------------------------------------------------


class LoginResponse(BaseModel):
    token: str


class RunResponse(BaseModel):
    run_id: str
    success: bool
    scenario_id: str
    years: list[int]
    row_count: int
    manifest_id: str
    # Story 21.8 / AC7: Trust warnings for exploratory data usage
    trust_warnings: list[str] = []
    # Story 23.1 / AC-4: Runtime mode of the executed run
    runtime_mode: Literal["live", "replay"] = "live"
    # Story 23.2 / AC-5: Population source classification from resolver
    population_source: Literal["bundled", "uploaded", "generated"] | None = None


class MemoryCheckResponse(BaseModel):
    should_warn: bool
    estimated_gb: float
    available_gb: float
    message: str


class IndicatorResponse(BaseModel):
    indicator_type: str
    data: dict[str, list[Any]]
    metadata: dict[str, Any]
    warnings: list[str]
    excluded_count: int


class ScenarioResponse(BaseModel):
    name: str
    policy_type: str
    description: str
    version: str
    policy: dict[str, Any]
    year_schedule: dict[str, int]
    baseline_ref: str | None = None


class TemplateListItem(BaseModel):
    id: str
    name: str
    type: str
    parameter_count: int
    description: str
    parameter_groups: list[str]
    is_custom: bool = False
    # Story 24.1 / AC-1: Runtime availability metadata
    runtime_availability: RuntimeAvailability = "live_unavailable"
    availability_reason: str | None = None
    # Story 25.1 / Task 1.5: Category ID for grouping and filtering
    category_id: str | None = None


class CategoryItem(BaseModel):
    """Policy category metadata — Story 25.1, AC-1.

    Categories define the data columns a policy operates on, compatible policy
    types, formula explanations, and descriptions for user understanding.
    """

    id: str  # e.g., "carbon_emissions", "income"
    label: str  # Human-readable name, e.g., "Carbon Emissions"
    columns: list[str]  # Data columns this category operates on
    compatible_types: list[str]  # Policy types that can use this category
    formula_explanation: str  # Plain-language formula description
    description: str  # What this category applies to


class TemplateDetailResponse(TemplateListItem):
    default_policy: dict[str, Any]


class CustomTemplateParameterSpec(BaseModel):
    """Specification for a single parameter of a custom template."""

    name: str
    type: str = "float"  # float | int | str
    default: float | int | str | None = None
    unit: str = ""
    min: float | None = None
    max: float | None = None


class CreateCustomTemplateRequest(BaseModel):
    """Request body for POST /api/templates/custom."""

    name: str
    description: str = ""
    parameters: list[CustomTemplateParameterSpec]


class CustomTemplateResponse(BaseModel):
    """Response for custom template creation."""

    name: str
    description: str
    parameter_count: int
    is_custom: bool = True
    # Story 24.1 / AC-1: Runtime availability metadata for custom templates
    runtime_availability: RuntimeAvailability = "live_unavailable"
    availability_reason: str | None = None


class CreateBlankPolicyRequest(BaseModel):
    """Request body for POST /api/templates/from-scratch — Story 25.3."""

    policy_type: str  # "tax" | "subsidy" | "transfer" (lowercase)
    category_id: str  # e.g., "carbon_emissions", "income"


class BlankPolicyResponse(BaseModel):
    """Response for blank policy creation — Story 25.3."""

    name: str  # Auto-generated: "{Type} — {Category}"
    policy_type: str  # "tax" | "subsidy" | "transfer"
    category_id: str  # Category ID
    parameters: dict[str, Any]  # Placeholder parameters with defaults
    parameter_groups: list[str]  # Default groups based on type
    rate_schedule: dict[str, float]  # Empty year-indexed schedule


class PopulationItem(BaseModel):
    id: str
    name: str
    households: int
    source: str
    year: int  # 0 when the file does not say


class ErrorResponse(BaseModel):
    error: str
    what: str
    why: str
    fix: str
    status_code: int


# ---------------------------------------------------------------------------
# Data fusion models — Story 17.1
# ---------------------------------------------------------------------------


class DataFusionSourceSelection(BaseModel):
    """A single data source selection for a fusion request."""

    provider: str  # "insee" | "eurostat" | "ademe" | "sdes"
    dataset_id: str


class IPFConstraintRequest(BaseModel):
    """An IPF marginal constraint specification."""

    dimension: str
    targets: dict[str, float]


class GeneratePopulationRequest(BaseModel):
    """Request body for POST /api/data-fusion/generate."""

    sources: list[DataFusionSourceSelection]
    merge_method: str = "uniform"  # "uniform" | "ipf" | "conditional"
    seed: int = 42
    ipf_constraints: list[IPFConstraintRequest] = []
    strata_columns: list[str] = []


class ColumnInfo(BaseModel):
    """Column metadata for a data source."""

    name: str
    type: str = ""
    description: str


class DataSourceItem(BaseModel):
    """Metadata for a single data source dataset.

    Story 21.2 / AC5: Includes evidence classification fields for data fusion sources.
    """

    id: str
    provider: str
    name: str
    description: str
    variable_count: int
    record_count: int | None = None
    source_url: str
    # Story 21.2 / AC5, AC7: Evidence classification fields using canonical Literal types
    # Story 21.2 code review fix: Removed defaults for Literal types - must be explicit
    origin: DataAssetOrigin  # All current providers are open-official
    access_mode: DataAssetAccessMode  # All current providers are fetched
    trust_status: DataAssetTrustStatus  # Official sources are production-safe
    data_class: Literal["structural"] = "structural"  # All fusion sources are structural in current phase


class DataSourceDetail(DataSourceItem):
    """Extended dataset metadata including column schema."""

    columns: list[ColumnInfo]


class MergeMethodParamSpec(BaseModel):
    """Parameter specification for a merge method."""

    name: str
    type: str
    description: str
    required: bool = False


class MergeMethodInfo(BaseModel):
    """Merge method metadata with plain-language descriptions."""

    id: str
    name: str
    what_it_does: str
    assumption: str
    when_appropriate: str
    tradeoff: str
    parameters: list[MergeMethodParamSpec]


class StepLogItem(BaseModel):
    """Log entry for one pipeline step."""

    step_index: int
    step_type: str
    label: str
    input_labels: list[str]
    output_rows: int
    output_columns: list[str]
    method_name: str | None = None
    duration_ms: float


class AssumptionRecordItem(BaseModel):
    """A single assumption from the pipeline assumption chain."""

    step_index: int
    step_label: str
    method: str
    description: str


class MarginalResultItem(BaseModel):
    """Validation result for a single marginal constraint."""

    dimension: str
    passed: bool
    max_deviation: float
    tolerance: float
    observed: dict[str, float]
    expected: dict[str, float]
    deviations: dict[str, float]


class ValidationResultResponse(BaseModel):
    """Overall population validation result."""

    all_passed: bool
    total_constraints: int
    failed_count: int
    marginal_results: list[MarginalResultItem]


class PopulationSummary(BaseModel):
    """Summary statistics for a generated population."""

    record_count: int
    column_count: int
    columns: list[str]


class GeneratePopulationResponse(BaseModel):
    """Response for POST /api/data-fusion/generate."""

    success: bool
    summary: PopulationSummary
    step_log: list[StepLogItem]
    assumption_chain: list[AssumptionRecordItem]
    validation_result: ValidationResultResponse | None = None
    # The server keeps the population: this ID opens it and runs it like any other
    population_id: str
    # Columns it lacks to simulate a carbon tax
    missing_columns: list[str]


# ---------------------------------------------------------------------------
# Portfolio models — Story 17.2
# ---------------------------------------------------------------------------


class PortfolioPolicyRequest(BaseModel):
    """A single policy entry in a portfolio create/update request.

    Story 25.3: Added optional policy_type, category_id, and parameter_groups for from-scratch policies.
    Story 25.4: Added optional editable_parameter_groups for editable parameter groups.
    """

    model_config = {"from_attributes": True, "extra": "forbid"}
    name: str
    policy_type: str
    rate_schedule: dict[str, float] = {}
    exemptions: list[dict[str, Any]] = []
    thresholds: list[dict[str, Any]] = []
    covered_categories: list[str] = []
    extra_params: dict[str, Any] = {}
    # Story 25.3: Optional fields for from-scratch policies
    category_id: str | None = None  # Category ID for from-scratch policies
    parameter_groups: list[str] = []  # Parameter groups for from-scratch policies
    # Story 25.4: Editable parameter groups (optional for backward compatibility)
    # Each group: {"id": str, "name": str, "parameter_ids": list[str]}
    editable_parameter_groups: list[dict[str, Any]] | None = None


class CreatePortfolioRequest(BaseModel):
    model_config = {"from_attributes": True, "extra": "forbid"}
    name: str
    description: str = ""
    policies: list[PortfolioPolicyRequest]


class UpdatePortfolioRequest(BaseModel):
    model_config = {"from_attributes": True, "extra": "forbid"}
    description: str | None = None
    policies: list[PortfolioPolicyRequest]


class ClonePortfolioRequest(BaseModel):
    model_config = {"from_attributes": True, "extra": "forbid"}
    new_name: str


class PolicyOverlap(BaseModel):
    """Two policies that apply to the same thing in the same years: their amounts add up."""

    model_config = {"from_attributes": True}
    policy_indices: list[int]
    years: list[int]
    categories: list[str]
    description: str


class ValidatePortfolioRequest(BaseModel):
    model_config = {"from_attributes": True, "extra": "forbid"}
    policies: list[PortfolioPolicyRequest]


class ValidatePortfolioResponse(BaseModel):
    model_config = {"from_attributes": True}
    overlaps: list[PolicyOverlap]


class PortfolioPolicyItem(BaseModel):
    """Story 25.3: Added optional category_id and parameter_groups for from-sscratch policies.
    Story 25.4: Added optional editable_parameter_groups for editable parameter groups.
    """

    model_config = {"from_attributes": True}
    name: str
    policy_type: str
    rate_schedule: dict[str, float]
    parameters: dict[str, Any]
    category_id: str | None = None  # Story 25.3: Category ID for from-scratch policies
    parameter_groups: list[str] = []  # Story 25.3: Parameter groups for from-scratch policies
    # Story 25.4: Editable parameter groups (optional for backward compatibility)
    # Each group: {"id": str, "name": str, "parameter_ids": list[str]}
    editable_parameter_groups: list[dict[str, Any]] | None = None


class PortfolioDetailResponse(BaseModel):
    model_config = {"from_attributes": True}
    name: str
    description: str
    version_id: str
    policies: list[PortfolioPolicyItem]
    policy_count: int


class PortfolioListItem(BaseModel):
    model_config = {"from_attributes": True}
    name: str
    description: str
    version_id: str
    policy_count: int


# ---------------------------------------------------------------------------
# Result models — Story 17.3
# ---------------------------------------------------------------------------


class ResultListItem(BaseModel):
    """Summary of a saved simulation result."""

    model_config = {"from_attributes": True}
    run_id: str
    timestamp: str
    run_kind: str  # "scenario" | "portfolio"
    start_year: int
    end_year: int
    row_count: int
    status: str
    data_available: bool  # True if SimulationResult is in cache
    template_name: str | None = None  # scenario runs only
    policy_type: str | None = None  # scenario runs only
    portfolio_name: str | None = None  # portfolio runs only


class ResultDetailResponse(BaseModel):
    """Full detail for a single simulation result."""

    model_config = {"from_attributes": True}
    run_id: str
    timestamp: str
    run_kind: str
    start_year: int
    end_year: int
    population_id: str | None
    seed: int | None
    row_count: int
    manifest_id: str
    scenario_id: str
    adapter_version: str
    started_at: str
    finished_at: str
    status: str
    data_available: bool
    template_name: str | None = None
    policy_type: str | None = None
    portfolio_name: str | None = None
    # Story 21.6 / AC6: Exogenous series fields for comparison dimension
    exogenous_series_hash: str | None = None
    exogenous_series_names: list[str] | None = None
    # Story 21.8 / AC4: Evidence assets from manifest (populated from RunManifest)
    evidence_assets: list[dict[str, Any]] | None = None
    # Story 23.1 / AC-4: Runtime mode from manifest
    runtime_mode: Literal["live", "replay"] = "live"
    # Story 23.2 / AC-5: Population source classification from resolver
    population_source: Literal["bundled", "uploaded", "generated"] | None = None
    # Populated only when data_available is True:
    indicators: dict[str, Any] | None = None
    columns: list[str] | None = None
    column_count: int | None = None


# ---------------------------------------------------------------------------
# Portfolio comparison models — Story 17.4
# ---------------------------------------------------------------------------


class PortfolioComparisonRequest(BaseModel):
    """Request for multi-run portfolio comparison."""

    run_ids: list[str]  # 2-5 run IDs; duplicates rejected
    baseline_run_id: str | None = None  # defaults to first run_id
    indicator_types: list[str] = Field(
        default_factory=lambda: ["distributional", "fiscal"]
    )
    include_welfare: bool = True
    include_deltas: bool = True
    include_pct_deltas: bool = True


class ComparisonData(BaseModel):
    """Comparison result for a single indicator type."""

    columns: list[str]
    data: dict[str, list[Any]]


class CrossMetricItem(BaseModel):
    """Single cross-comparison metric ranking portfolios."""

    criterion: str
    best_portfolio: str
    value: float
    all_values: dict[str, float]


class PortfolioComparisonResponse(BaseModel):
    """Response for multi-run portfolio comparison."""

    comparisons: dict[str, ComparisonData]  # keyed by indicator type
    cross_metrics: list[CrossMetricItem]
    portfolio_labels: list[str]
    metadata: dict[str, Any]
    warnings: list[str]


# ---------------------------------------------------------------------------
# Decision viewer models — Story 17.5
# ---------------------------------------------------------------------------


class DecisionSummaryRequest(BaseModel):
    """Request for decision outcome summary."""

    run_id: str
    domain_name: str | None = None  # None = all domains
    group_by: str | None = None  # "decile" or None
    group_value: str | None = None  # e.g., "3" for D3; None = all
    year: int | None = None  # If set, include mean probabilities in response


class YearlyOutcome(BaseModel):
    """Decision outcomes for a single year."""

    year: int
    total_households: int
    counts: dict[str, int]  # alternative_id → count
    percentages: dict[str, float]  # alternative_id → percentage (0–100)
    mean_probabilities: dict[str, float] | None = None  # only when year detail requested


class DomainSummary(BaseModel):
    """Summary of decision outcomes for a single domain across years."""

    domain_name: str
    alternative_ids: list[str]
    alternative_labels: dict[str, str]
    yearly_outcomes: list[YearlyOutcome]
    eligibility: dict[str, int] | None = None  # keys: n_total, n_eligible, n_ineligible


class DecisionSummaryResponse(BaseModel):
    """Response for decision outcome summary."""

    run_id: str
    domains: list[DomainSummary]
    metadata: dict[str, Any]
    warnings: list[str]


# ---------------------------------------------------------------------------
# Population explorer models — Story 20.7
# ---------------------------------------------------------------------------


class PopulationLibraryItem(BaseModel):
    """Extended population item with dual-field evidence classification.

    Story 21.2 / AC1: Preserves legacy origin for UI behavior compatibility
    while adding canonical evidence governance from Story 21.1.

    Dual-field design:
    - Legacy origin field: Preserved for edit/delete button visibility and backward compatibility
    - Canonical fields: Added for evidence governance (canonical_origin, access_mode, trust_status)

    Story 21.4 / AC5: Added is_synthetic boolean field for easier UI filtering.
    """

    id: str
    name: str
    households: int
    source: str
    year: int  # 0 when the file does not say
    # Legacy field preserved for UI compatibility (edit/delete button logic)
    origin: Literal["built-in", "generated", "uploaded"]
    # Story 21.2 / AC1, AC7: New canonical fields for evidence governance
    canonical_origin: DataAssetOrigin  # "open-official" | "synthetic-public"
    access_mode: DataAssetAccessMode  # "bundled" | "fetched"
    trust_status: DataAssetTrustStatus  # "production-safe" | "exploratory" | ...
    column_count: int
    created_date: str | None = None  # ISO 8601 UTC for generated/uploaded, null for built-in
    # What a population merged on screen assumes, one sentence per merge, with the rows left out
    merge_assumptions: list[str] = []

    @computed_field
    def is_synthetic(self) -> bool:
        """Story 21.4 / AC5: Computed field - True if canonical_origin is synthetic-public."""
        return bool(self.canonical_origin == "synthetic-public")


class PopulationPreviewColumnInfo(BaseModel):
    """Column metadata for population preview."""

    name: str
    type: str  # "integer" | "float" | "string" | "boolean"
    description: str


class PopulationPreviewResponse(BaseModel):
    """Paginated row preview with column metadata."""

    id: str
    name: str
    rows: list[dict[str, Any]]  # max 100 rows
    columns: list[PopulationPreviewColumnInfo]
    total_rows: int


class ColumnProfileNumeric(BaseModel):
    """Numeric column profile with statistics and histogram."""

    type: Literal["numeric"]
    count: int
    nulls: int
    null_pct: float
    min: float
    max: float
    mean: float
    median: float
    std: float
    percentiles: dict[str, float]  # p1, p5, p25, p50, p75, p95, p99
    histogram_buckets: list[dict[str, Any]]  # [{"bin_start": 0, "bin_end": 10, "count": 123}, ...]


class ColumnProfileCategorical(BaseModel):
    """Categorical column profile with value counts."""

    type: Literal["categorical"]
    count: int
    nulls: int
    null_pct: float
    cardinality: int
    value_counts: list[dict[str, Any]]  # [{"value": "x", "count": 123}, ...]


class ColumnProfileBoolean(BaseModel):
    """Boolean column profile with true/false counts."""

    type: Literal["boolean"]
    count: int
    nulls: int
    null_pct: float
    true_count: int
    false_count: int


ColumnProfile = ColumnProfileNumeric | ColumnProfileCategorical | ColumnProfileBoolean


class ColumnProfileEntry(BaseModel):
    """Single column profile entry."""

    name: str
    profile: ColumnProfile  # counts the rows of the file
    # Same figures with each row counted as the households it stands for, when it has a weight
    households: ColumnProfile | None = None


class PopulationProfileResponse(BaseModel):
    """Per-column profile statistics for a population."""

    id: str
    columns: list[ColumnProfileEntry]
    why_rows: str | None = None  # Why only the rows are counted, when households cannot be


class PopulationCrosstabResponse(BaseModel):
    """Cross-tabulation of two columns."""

    col_a: str
    col_b: str
    data: list[dict[str, Any]]  # flattened crosstab with col_a, col_b, count columns
    truncated: bool = False  # true if results limited to top 1000 combinations


class PopulationUploadResponse(BaseModel):
    """Upload validation feedback."""

    id: str
    name: str
    row_count: int
    column_count: int
    matched_columns: list[str]
    unrecognized_columns: list[str]
    missing_required: list[str]
    valid: bool


# ---------------------------------------------------------------------------
# Population comparison models — Story 21.4
# ---------------------------------------------------------------------------


class NumericColumnComparison(BaseModel):
    """Comparison of a single numeric column between observed and synthetic populations.

    Story 21.4 / AC3, AC8.
    """

    column_name: str
    observed_mean: float
    synthetic_mean: float
    relative_diff_pct: float
    observed_median: float
    synthetic_median: float
    observed_std: float
    synthetic_std: float
    observed_p10: float
    synthetic_p10: float
    observed_p50: float
    synthetic_p50: float
    observed_p90: float
    synthetic_p90: float


class PopulationComparisonResponse(BaseModel):
    """Response for GET /api/populations/compare.

    Story 21.4 / AC4, AC8.
    """

    observed_asset_id: str
    synthetic_asset_id: str
    row_counts: dict[str, int]  # {"observed": N, "synthetic": M}
    column_counts: dict[str, int]
    common_numeric_columns: list[str]
    numeric_comparison: dict[str, NumericColumnComparison]
    trust_labels: dict[str, dict[str, str]]  # Per-asset governance fields


# ---------------------------------------------------------------------------
# Validation/preflight models — Story 20.7
# ---------------------------------------------------------------------------


class PreflightRequest(BaseModel):
    """Request for pre-execution validation."""

    scenario: dict[str, Any]  # WorkspaceScenario serialized as dict
    population_id: str | None = None
    template_name: str | None = None
    # Story 23.5 / AC-1, AC-4: Runtime mode for validation
    runtime_mode: Literal["live", "replay"] = "live"


class ValidationCheckResult(BaseModel):
    """Result of a single validation check."""

    id: str
    label: str
    passed: bool
    severity: Literal["error", "warning"]
    message: str


class PreflightResponse(BaseModel):
    """Response for pre-execution validation."""

    passed: bool
    checks: list[ValidationCheckResult]
    warnings: list[str]


# ---------------------------------------------------------------------------
# Exogenous asset models — Story 21.6
# ---------------------------------------------------------------------------


class ExogenousAssetRequest(BaseModel):
    """Request body for creating an exogenous time series asset.

    Story 21.6 / AC8.
    """

    name: str
    description: str
    origin: Literal["open-official", "open-third-party", "proprietary"]
    access_mode: Literal["bundled", "fetched", "uploaded"]
    trust_status: Literal["production-safe", "exploratory", "deprecated"]
    source_url: str = ""
    license: str = ""
    version: str = ""
    geographic_coverage: list[str] = []
    years: list[int] = []
    intended_use: str = ""
    redistribution_allowed: bool = True
    redistribution_notes: str = ""
    update_cadence: str = ""
    quality_notes: str = ""
    references: list[str] = []
    # Exogenous-specific fields
    unit: str
    values: dict[str, float]  # Year (string key) → value mapping
    frequency: str = "annual"
    source: str = ""
    vintage: str = ""
    interpolation_method: Literal["linear", "step", "none"] = "linear"
    aggregation_method: str = "mean"
    revision_policy: str = ""


class ExogenousAssetResponse(BaseModel):
    """Response for exogenous asset listing and retrieval.

    Story 21.6 / AC8.
    """

    # Descriptor fields
    asset_id: str
    name: str
    description: str
    data_class: Literal["exogenous"]
    origin: Literal["open-official", "open-third-party", "proprietary"]
    access_mode: Literal["bundled", "fetched", "uploaded"]
    trust_status: Literal["production-safe", "exploratory", "deprecated"]
    source_url: str
    license: str
    version: str
    geographic_coverage: list[str]
    years: list[int]
    intended_use: str
    redistribution_allowed: bool
    redistribution_notes: str
    update_cadence: str
    quality_notes: str
    references: list[str]
    # Exogenous-specific fields
    unit: str
    values: dict[int, float]  # Year → value mapping
    frequency: str
    source: str
    vintage: str
    interpolation_method: str
    aggregation_method: str
    revision_policy: str


# ---------------------------------------------------------------------------
# Technology set models — Story 28.1
# ---------------------------------------------------------------------------


class TechnologyAlternativeModel(BaseModel):
    """Alternative in a technology set.

    Story 28.1, AC-3: Pydantic model for TechnologyAlternative serialization.
    """

    id: str
    name: str
    attributes: dict[str, Any] = {}


class DomainTechnologySetResponse(BaseModel):
    """Per-domain technology set response.

    Story 28.1, AC-3: Pydantic model for DomainTechnologySet API response.
    """

    domain: str  # "heating" | "vehicle"
    enabled: bool
    alternatives: list[TechnologyAlternativeModel]
    referenceAlternativeId: str | None = None
    costColumn: str | None = None


class TechnologySetResponse(BaseModel):
    """Full technology set response with version and all domains.

    Story 28.1, AC-3: Pydantic model for TechnologySet API response.
    """

    version: str  # e.g., "fr-default-2026-04-26"
    domains: dict[str, DomainTechnologySetResponse]
