# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Pydantic v2 request/response models for the ReformLab API.

All HTTP serialization models live here. Domain layer uses frozen dataclasses;
the server layer creates parallel Pydantic models for wire format translation.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Mapping, Sequence
from typing import Annotated, Any, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    FiniteFloat,
    field_validator,
    model_validator,
)

from reformlab.orchestrator.runner import years_kept
from reformlab.templates.current_law import ComparisonPoint
from reformlab.text import Refusal, Text, Written, said

_SAFE_IDENTIFIER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
_MIN_RUN_YEAR = 1900
_MAX_RUN_YEAR = 2100


def _validate_safe_identifier(value: str | None, field_name: str) -> str | None:
    """Reject empty or path-like identifiers before they reach filesystem-backed stores."""
    if value is None:
        return None
    if not _SAFE_IDENTIFIER_RE.fullmatch(value) or ".." in value:
        raise ValueError(
            Text(
                f"{field_name} must contain only letters, digits, dots, underscores or hyphens",
                f"{field_name} ne doit contenir que des lettres, des chiffres, des points et des tirets",
            )
        )
    return value


# What pydantic finds wrong in a field, by its name for it. Another problem keeps its English words
_WRONG_FIELD_IN_FRENCH = {
    "missing": "ce champ est obligatoire",
    "extra_forbidden": "ce champ n'existe pas",
    "bool_parsing": "il faut true ou false",
    "bool_type": "il faut true ou false",
    "dataclass_type": "il faut un texte dans les deux langues, en et fr",
    "dict_type": "il faut un objet JSON",
    "float_parsing": "il faut un nombre",
    "float_type": "il faut un nombre",
    "int_from_float": "il faut un nombre entier",
    "int_parsing": "il faut un nombre entier",
    "int_type": "il faut un nombre entier",
    "json_invalid": "ce n'est pas du JSON",
    "list_type": "il faut une liste",
    "literal_error": "il faut {expected}",
    "string_type": "il faut un texte",
}


def why_wrong(errors: Iterable[Mapping[str, Any]]) -> Text:
    """Name the fields that are wrong, and say why: the words of our own rules, else those of pydantic."""
    problems = []
    for error in errors:
        field = ".".join(map(str, error["loc"])) or "request"
        context, english = error.get("ctx", {}), error["msg"]
        cause, expected = context.get("error"), str(context.get("expected")).replace(" or ", " ou ")
        french = _WRONG_FIELD_IN_FRENCH.get(error["type"], english).replace("{expected}", expected)
        why = said(cause) if isinstance(cause, Exception) else Text(english, french)
        problems.append(Text(f"{field}: {why.en}", f"{field} : {why.fr}"))
    return Text("; ".join(one.en for one in problems), " ; ".join(one.fr for one in problems))


def wrong_fields(errors: Iterable[Mapping[str, Any]]) -> Refusal:
    """Refuse a request, and name the fields that are wrong."""
    return Refusal(
        Text("The server does not accept this request", "Le serveur n'accepte pas cette demande"),
        why_wrong(errors),
        Text("Correct the fields named above", "Corrigez les champs nommés ci-dessus"),
    )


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
    # The results keep one year in so many, and the last one. Households decide every year all the same
    step_years: Literal[1, 2, 5, 10] = 1
    population_id: str | None = None
    seed: int | None = None
    baseline_id: str | None = None
    portfolio_name: Written | None = None  # set for portfolio runs
    # The policies as composed on screen, saved or not. portfolio_name is then only their name.
    policies: list[PortfolioPolicyRequest] | None = None
    policy_type: str | None = None  # for metadata recording
    # What households decide over the years: the id of a decision of the population or of an example, or one
    # that the user wrote, as JSON: see investment/reader.py. Those that a policy changes are added
    decisions: list[str | dict[str, Any]] = []
    # What the effects are compared with.
    compare_with: ComparisonPoint = "current_law"
    # Every household, or only the results by year, tenth of households and these columns
    keep: Literal["households", "groups"] = "households"
    group_by: list[str] = []

    @field_validator("population_id")
    @classmethod
    def _validate_population_id(cls, value: str | None) -> str | None:
        return _validate_safe_identifier(value, "population_id")

    @field_validator("policy")
    @classmethod
    def _validate_rates(cls, value: dict[str, Any]) -> dict[str, Any]:
        rates = value.get("rate_schedule")
        for year, rate in rates.items() if isinstance(rates, dict) else ():
            if isinstance(rate, bool) or not isinstance(rate, int | float) or not math.isfinite(rate):
                raise ValueError(
                    Text(
                        f"the rate for {year} must be a number (0 for no tax), got {rate!r}",
                        f"le taux de {year} doit être un nombre (0 pour aucune taxe), pas {rate!r}",
                    )
                )
        return value

    @field_validator("start_year", "end_year")
    @classmethod
    def _validate_run_year_bounds(cls, value: int) -> int:
        if value < _MIN_RUN_YEAR or value > _MAX_RUN_YEAR:
            raise ValueError(
                Text(
                    f"the year must be between {_MIN_RUN_YEAR} and {_MAX_RUN_YEAR}",
                    f"l'année doit être comprise entre {_MIN_RUN_YEAR} et {_MAX_RUN_YEAR}",
                )
            )
        return value

    @model_validator(mode="after")
    def _validate_run_year_order(self) -> Self:
        if self.start_year > self.end_year:
            raise ValueError(
                Text(
                    f"the first year, {self.start_year}, is after the last one, {self.end_year}",
                    f"la première année, {self.start_year}, est après la dernière, {self.end_year}",
                )
            )
        return self

    @property
    def years(self) -> tuple[int, ...]:
        """The years of the results."""
        return years_kept(self.start_year, self.end_year, self.step_years)


# Tenths of households ("decile"), a column of the results, or several to cross them, each once
GroupBy = Annotated[
    list[str],
    BeforeValidator(
        lambda given: [given] if isinstance(given, str) else given, json_schema_input_type=str | list[str]
    ),
    AfterValidator(lambda columns: [*dict.fromkeys(columns)] or ["decile"]),
]


class EffectsRequest(BaseModel):
    run_id: str
    group_by: GroupBy = ["decile"]


class IndicatorRequest(BaseModel):
    run_id: str
    group_by: str = "decile"  # tenths of households, or a column of the results
    income_field: str = "income"
    by_year: bool = False


class ViewRequest(BaseModel):
    """A chart of a run: what it shows, and the groups of households, two at most."""

    model_config = ConfigDict(extra="forbid")

    run_id: str
    view: Literal["means", "spread", "distribution", "points", "aid", "owned", "budget"]
    by: list[str] = []
    year: int | None = None
    # Limits of a distribution: the lowest, the highest and what separates two, to compare two runs
    bands: tuple[FiniteFloat, FiniteFloat, Annotated[FiniteFloat, Field(gt=0)]] | None = None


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
    population_source: Literal["bundled", "uploaded"] | None = None


class MemoryCheckResponse(BaseModel):
    should_warn: bool
    estimated_gb: float
    available_gb: float
    message: Written  # empty without a warning


class GroupColumn(BaseModel):
    """A column of a population that can group the results of a run."""

    name: str
    meaning: Text | None  # none for a column that is not a usual one
    values: list[Any]  # at most 50, and None when some households have no value
    labels: dict[str, Text]  # the words for these values, when the recipe of the population gives them


class GroupColumnsResponse(BaseModel):
    rows: int  # of the population
    columns: list[GroupColumn]


class IndicatorResponse(BaseModel):
    indicator_type: str
    data: dict[str, list[Any]]
    metadata: dict[str, Any]
    warnings: Sequence[Written]


class ParameterItem(BaseModel):
    """What a user can change in a policy: see ``templates/parameters.py``."""

    model_config = {"from_attributes": True}
    name: str
    group: Text
    label: Text
    unit: Text
    percent: bool
    in_force: float
    lowest: float
    highest: float
    source: str


class TemplateItem(BaseModel):
    id: str
    name: Written
    type: str
    type_name: Written
    law_name: Written | None  # None for a policy that comes with its own comparison
    description: Written
    default_policy: dict[str, Any]
    parameters: list[ParameterItem]
    start_year: int
    end_year: int


# ---------------------------------------------------------------------------
# Portfolio models
# ---------------------------------------------------------------------------


class PortfolioPolicyRequest(BaseModel):
    """One policy of a set, as the screen sends it."""

    model_config = {"from_attributes": True, "extra": "forbid"}
    name: Written
    policy_type: str
    rate_schedule: dict[str, float] = {}
    exemptions: list[dict[str, Any]] = []
    thresholds: list[dict[str, Any]] = []
    covered_categories: list[str] = []
    extra_params: dict[str, Any] = {}


class CreatePortfolioRequest(BaseModel):
    model_config = {"from_attributes": True, "extra": "forbid"}
    name: str
    description: str = ""
    policies: list[PortfolioPolicyRequest]


class UpdatePortfolioRequest(BaseModel):
    model_config = {"from_attributes": True, "extra": "forbid"}
    description: str | None = None
    policies: list[PortfolioPolicyRequest]


class PolicyOverlap(BaseModel):
    """Two policies that apply to the same thing in the same years: their amounts add up."""

    model_config = {"from_attributes": True}
    policy_indices: list[int]
    years: list[int]
    categories: list[str]
    description: Text


class ValidatePortfolioRequest(BaseModel):
    model_config = {"from_attributes": True, "extra": "forbid"}
    policies: list[PortfolioPolicyRequest]


class ValidatePortfolioResponse(BaseModel):
    model_config = {"from_attributes": True}
    overlaps: list[PolicyOverlap]


class PortfolioPolicyItem(BaseModel):
    """One policy of a saved set."""

    model_config = {"from_attributes": True}
    name: Written
    policy_type: str
    rate_schedule: dict[str, float]
    parameters: dict[str, Any]


class PortfolioDetailResponse(BaseModel):
    model_config = {"from_attributes": True}
    name: str
    description: Written
    version_id: str
    policies: list[PortfolioPolicyItem]
    policy_count: int


class PortfolioListItem(BaseModel):
    model_config = {"from_attributes": True}
    name: str
    description: Written
    version_id: str
    policy_count: int


# ---------------------------------------------------------------------------
# Result models
# ---------------------------------------------------------------------------


class ResultListItem(BaseModel):
    """Summary of a saved simulation result."""

    model_config = {"from_attributes": True}
    run_id: str
    timestamp: str
    # Why the run cannot be read. All that follows is then empty, except its name in portfolio_name, and its
    # policies when its record still gives them
    problem: Written | None = None
    run_kind: str  # "scenario" | "portfolio"
    start_year: int | None
    end_year: int | None
    population_id: str | None
    row_count: int  # of the table that the run kept
    status: str
    data_available: bool  # the results can be read, by household or by group
    keep: str  # "households" or "groups"
    template_name: str | None = None  # scenario runs only
    policy_type: str | None = None  # scenario runs only
    portfolio_name: Written | None = None  # portfolio runs only
    policies: list[PortfolioPolicyItem]  # as they were computed, whatever the name says
    policy_names: list[Written]  # of their types, such as "carbon tax", each one once
    population_name: Written | None
    # None when an older version saved the run without them
    investment_decisions: bool | None
    compare_with: ComparisonPoint | None


class ResultDetailResponse(BaseModel):
    """Full detail for a single simulation result."""

    model_config = {"from_attributes": True}
    run_id: str
    timestamp: str
    run_kind: str
    start_year: int
    end_year: int
    step_years: int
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
    keep: str
    template_name: str | None = None
    policy_type: str | None = None
    portfolio_name: Written | None = None
    population_source: Literal["bundled", "uploaded"] | None = None
    # Only when data_available is true:
    investment_decisions: bool | None = None  # households bought cars and heating systems
    columns: list[str] | None = None
    column_count: int | None = None


# ---------------------------------------------------------------------------
# Portfolio comparison models
# ---------------------------------------------------------------------------


class ComparisonRequest(BaseModel):
    """Two to five runs to compare, by tenth of households or by a column of the results."""

    run_ids: list[str]
    baseline_run_id: str | None = None  # the first run when left out
    group_by: str = "decile"


class ComparisonResponse(BaseModel):
    """Indicators of several runs, with one column of values per run."""

    labels: list[str]
    baseline: str
    comparisons: dict[str, dict[str, list[Any]]]  # distributional, fiscal and welfare
    warnings: list[str]


# ---------------------------------------------------------------------------
# Investment decisions
# ---------------------------------------------------------------------------


class InvestmentParameter(BaseModel):
    """A value behind what households buy, and where it comes from."""

    name: str
    role: Text  # what the value is for
    label: Text
    unit: Text
    value: float | list[float] | dict[str, float]  # for all, by tenth, or by year or group
    source: Text
    by: str = ""  # the column whose groups have their own number
    percent_of: str | None = None  # the value that it is a share of
    can_change: bool = False  # by a policy
    assumption: Text | None = None  # what the source does not measure
    tested_range: tuple[float, float] | None = None


class DecisionRequest(BaseModel):
    """A decision that a user wrote, as JSON, and those that households take before it, by id or as JSON."""

    model_config = ConfigDict(extra="forbid")

    written: dict[str, Any]
    before: list[str | dict[str, Any]] = []


class DecisionOption(BaseModel):
    """One of the choices. ``values`` and ``aid`` name the documented values behind what it costs."""

    id: str
    way: Text | None  # the market, such as "New car", when the decision has several
    name: Written
    values: dict[str, str]  # by "share", "price" and "bill"
    aid: dict[str, str]  # by payer: see PAYERS in templates/purchase_aid.py


class DecisionItem(BaseModel):
    """What households can decide, with every value behind it and who can take it."""

    id: str
    name: Written
    population: str | None  # the one that describes it. None: an example, or the decision of a user
    who: Text
    first_year: int | None  # None: the first year simulated
    options: list[DecisionOption]
    parameters: list[InvestmentParameter]
    classes: dict[str, list[str]]  # the groups that it makes of households, by column
    words: dict[str, Text]  # how it says them, its options and its columns
    columns: dict[str, dict[str, Text]]  # the words for each column of the populations, and for its values
    assumptions: list[Text]
    populations: list[str]  # those that can take it
    problems: dict[str, Text]  # why each other one cannot
    written: dict[str, Any]


class OptionCost(BaseModel):
    """What an option costs, in EUR: its price, the aid of each payer and the bills of a year."""

    model_config = ConfigDict(from_attributes=True)

    price: float | None  # None: the decision does not give it
    aid: dict[str, float]
    bill: float | None


class OptionItem(BaseModel):
    """What an option is for those who choose in the first year: means over those who can take it."""

    decision: str
    way: str
    option: str
    deciders: float  # how many choose in the year
    share: float  # of them take it today
    today: OptionCost | None  # None: nobody can take it
    with_policies: OptionCost | None


# ---------------------------------------------------------------------------
# Population explorer models
# ---------------------------------------------------------------------------


class Problem(BaseModel):
    """What prevents something from being used, in words for the person at the screen."""

    what: Text
    why: Text
    fix: Text


class PopulationLibraryItem(BaseModel):
    """A population in the list. One that cannot be used gives its ``problem`` and no figures."""

    id: str
    name: Written  # the one of the file for a table that a user uploaded
    origin: Literal["bundled", "uploaded"]
    description: Text | None = None
    years: list[int] = []
    rows: int | None = None
    households: int | None = None  # the rows, each counted for the households it stands for
    unit: Literal["household", "tax_household"] = "household"  # what ``households`` counts
    warnings: list[Written] = []
    checks_passed: int = 0
    checks_total: int = 0
    can_be_changed: bool = (
        False  # its description and its tables are on this server, see ``PopulationInputs``
    )
    problem: Problem | None = None


class RecipeSource(BaseModel):
    """A public file or page that a population comes from."""

    id: str
    title: Written
    url: str
    file: str | None = None
    sha256: str | None = None
    published: Written | None = None
    downloaded: Written | None = None
    licence: Written | None = None


class RecipeFigure(BaseModel):
    """One figure among several, with the words that say which one."""

    label: Text
    value: Any


class RecipeStep(BaseModel):
    """One operation in the making of a population."""

    method: Text
    description: Text
    seed: int | None = None
    counts: list[RecipeFigure] = []


class RecipeAssumption(BaseModel):
    """A value chosen to make a population, with the range of the other plausible ones."""

    name: str
    label: Text
    value: Any  # a number, a list of numbers, a text or a list of figures
    unit: Text | None = None
    range: Text
    source: Text | None = None
    assumption: Text | None = None  # why it had to be supposed, when no source gives it


class RecipeCheck(BaseModel):
    """A total of the population next to the published one."""

    name: Text
    obtained: float
    published: float
    unit: Text
    source: Text
    tolerance: float | None = None
    passed: bool
    explanation: Text | None = None
    policy: str = ""  # the type of the only policy that this check is about
    ours: bool = False  # ``published`` is then our own calculation: nobody published it


class ComparedLine(BaseModel):
    """A line of a table of a source, as it is written, and what the households give.

    ``in_percent`` is the same figure in % of its table or of its group, which make 100. ``obtained`` is in
    this %, or in the unit of a mean. A table with a case missing is so read as if it had all of them.
    """

    case: Text
    published: float
    in_percent: float | None
    obtained: float | None
    gap: float | None


class ComparedTable(BaseModel):
    """A table of a source next to the households. ``used``: it made them, and was not kept aside.

    ``absent``: what it says and no household has, often another word for a case of the other tables.
    """

    table: str
    about: Text
    gives: Literal["count", "share", "mean"]
    used: bool
    lines: list[ComparedLine]
    absent: list[Text]


class Closeness(BaseModel):
    """How many figures of the tables the households give, within so many points, or % for a mean."""

    used: bool
    close: int
    compared: int
    within: float


class LinkedPair(BaseModel):
    """Two columns, and how it is known that they go together: ``apart`` when nothing says it."""

    columns: tuple[str, str]
    known: Literal["seen", "estimated", "assumed", "apart"]
    strength: float | None


class PopulationInputs(BaseModel):
    """What makes a population, as the screen changes it: the description, and each table by its name."""

    description: dict[str, Any]
    tables: dict[str, str]


class PopulationDetailResponse(PopulationLibraryItem):
    """A population and its recipe. A table that a user uploaded only has warnings."""

    sources: list[RecipeSource] = []
    steps: list[RecipeStep] = []
    assumptions: list[RecipeAssumption] = []
    checks: list[RecipeCheck] = []
    values: dict[str, dict[str, Text]] = {}  # the words for the values of a column
    # Of a population made on this server
    tables: list[ComparedTable] = []
    closeness: list[Closeness] = []
    pairs: list[LinkedPair] = []
    names: dict[str, Text] = {}  # the words for its columns


class TableColumn(BaseModel):
    """A column that the simulation reads in a table."""

    name: str
    label: Text
    unit: Text | None
    rule: Text
    required: bool
    energy: bool


class PopulationPreviewColumnInfo(BaseModel):
    """Column metadata for population preview."""

    name: str
    type: str  # "integer" | "float" | "string" | "boolean"
    description: Text | None  # what it is, with its unit; none for a column that is not a usual one


class PopulationPreviewResponse(BaseModel):
    """Paginated row preview with column metadata."""

    id: str
    name: Written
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
    percentiles: dict[str, float]  # p1, p5, p10, p25, p50, p75, p90, p95, p99
    histogram_buckets: list[dict[str, Any]]  # [{"bin_start": 0, "bin_end": 10, "count": 123}, ...]


class ColumnProfileCategorical(BaseModel):
    """Counts of the most frequent values of a column that holds no numbers, or nothing."""

    type: Literal["categorical"]
    count: int
    nulls: int
    null_pct: float
    cardinality: int
    value_counts: list[dict[str, Any]]  # [{"value": "x", "count": 123}, ...]


ColumnProfile = ColumnProfileNumeric | ColumnProfileCategorical


class ColumnProfileEntry(BaseModel):
    """Single column profile entry."""

    name: str
    profile: ColumnProfile  # counts the rows of the file
    # Same figures with each row counted as the households it stands for; none for the weight itself
    households: ColumnProfile | None = None


class PopulationProfileResponse(BaseModel):
    """Per-column profile statistics for a population."""

    id: str
    columns: list[ColumnProfileEntry]


class PopulationCrosstabResponse(BaseModel):
    """Cross-tabulation of two columns."""

    col_a: str
    col_b: str
    data: list[dict[str, Any]]  # flattened crosstab with col_a, col_b, count columns
    truncated: bool = False  # true if results limited to top 1000 combinations
