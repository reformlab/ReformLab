# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A weighted panel must give the same results as the panel with its rows repeated."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pytest
import yaml

from reformlab.computation.types import ComputationResult
from reformlab.data.emission_factors import household_fuel_emission_index
from reformlab.data.weights import (
    WEIGHT_COLUMN,
    aggregate_field,
    household_weights,
    weighted_deciles,
    weighted_median,
)
from reformlab.governance.benchmarking import run_benchmark_suite
from reformlab.indicators import (
    DistributionalConfig,
    FiscalConfig,
    GeographicConfig,
    IndicatorResult,
    WelfareConfig,
    compute_distributional_indicators,
    compute_fiscal_indicators,
    compute_geographic_indicators,
    compute_welfare_indicators,
)
from reformlab.orchestrator.panel import PanelOutput
from reformlab.orchestrator.portfolio_step import (
    PortfolioComputationStepError,
    _merge_policy_results,
)
from reformlab.server.routes.decisions import _count_alternatives
from reformlab.templates.carbon_tax import (
    aggregate_by_decile,
    compute_carbon_tax,
    simulate_household_carbon_tax,
)
from reformlab.templates.portfolios.portfolio import PolicyConfig, PolicyPortfolio
from reformlab.templates.registry import ScenarioRegistry
from reformlab.templates.schema import (
    CarbonTaxParameters,
    PolicyParameters,
    PolicyType,
    RebateParameters,
)

_RNG = np.random.default_rng(7)
_COPIES = _RNG.integers(1, 6, size=60)


def _population(repeat: bool) -> pa.Table:
    """Sixty households, with integer weights or with each row repeated that often."""
    rng = np.random.default_rng(11)
    income = rng.permutation(np.linspace(9_000, 90_000, 60))
    emissions = rng.uniform(0.5, 8.0, size=60)
    region = np.array(["11", "24", "84"])[np.arange(60) % 3]
    index = np.repeat(np.arange(60), _COPIES) if repeat else np.arange(60)
    return pa.table(
        {
            "household_id": np.arange(len(index)),
            "income": income[index],
            "carbon_emissions": emissions[index],
            "region_code": region[index],
            WEIGHT_COLUMN: np.ones(len(index)) if repeat else _COPIES.astype(float),
        }
    )


def _panel(repeat: bool, rate: float, redistribution: str) -> PanelOutput:
    population = _population(repeat)
    policy = CarbonTaxParameters(
        rate_schedule={2026: rate},
        covered_categories=("transport_fuel", "heating_fuel", "natural_gas"),
        redistribution_type=redistribution,
        income_weights={f"decile_{d}": 2.0 - d / 10 for d in range(1, 11)},
    )
    households, _ = simulate_household_carbon_tax(population, policy, 2026)
    households = households.append_column("region_code", population.column("region_code"))
    return PanelOutput(
        table=households.append_column("year", pa.array([2026] * households.num_rows)), metadata={}
    )


def _without_weights(panel: PanelOutput) -> PanelOutput:
    return PanelOutput(table=panel.table.drop_columns([WEIGHT_COLUMN]), metadata={})


def _values(result: IndicatorResult, without: tuple[str, ...] = ()) -> dict[tuple[object, ...], object]:
    table = result.to_table()
    keys = [c for c in table.column_names if c != "value"]
    return {
        tuple(row[k] for k in keys): row["value"]
        for row in table.to_pylist()
        if row["metric"] not in without
    }


@pytest.mark.parametrize("redistribution", ["", "lump_sum", "progressive_dividend"])
def test_weights_and_repeated_rows_agree(redistribution: str) -> None:
    """The repeated panel has no weight column, so it goes through the unweighted code.

    Deciles are the exception: the two definitions differ on a few rows, so that
    comparison keeps a weight of one per repeated row.
    """
    weighted, repeated = (_panel(r, 100.0, redistribution) for r in (False, True))
    before, before_repeated = (_panel(r, 0.0, "") for r in (False, True))
    fiscal = FiscalConfig(revenue_fields=["carbon_tax"], cost_fields=["redistribution"])
    by_region = WelfareConfig(group_by_decile=False, group_by_region=True, threshold=40.0)
    # Arrow approximates the unweighted median, so it cannot be compared exactly.
    median = ("median",)

    pairs = [
        (
            _values(compute_fiscal_indicators(weighted, fiscal)),
            _values(compute_fiscal_indicators(_without_weights(repeated), fiscal)),
        ),
        (
            _values(compute_geographic_indicators(weighted, GeographicConfig()), median),
            _values(
                compute_geographic_indicators(_without_weights(repeated), GeographicConfig()), median
            ),
        ),
        (
            _values(compute_welfare_indicators(before, weighted, by_region)),
            _values(
                compute_welfare_indicators(
                    _without_weights(before_repeated), _without_weights(repeated), by_region
                )
            ),
        ),
        (
            _values(compute_distributional_indicators(weighted, DistributionalConfig())),
            _values(compute_distributional_indicators(repeated, DistributionalConfig())),
        ),
    ]
    for one, other in pairs:
        assert one.keys() == other.keys()
        for key, value in one.items():
            assert value == pytest.approx(other[key], rel=1e-9, abs=1e-6), key


def test_neutral_households_are_counted_as_households() -> None:
    before, after = _panel(False, 0.0, ""), _panel(False, 100.0, "")
    values = _values(
        compute_welfare_indicators(
            before,
            after,
            WelfareConfig(group_by_decile=False, group_by_region=True, threshold=300.0),
        )
    )
    by_metric = {
        metric: sum(v for k, v in values.items() if metric in k)
        for metric in ("winner_count", "loser_count", "neutral_count")
    }
    tax = after.table.column("carbon_tax").to_numpy()
    assert by_metric["neutral_count"] == _COPIES[tax <= 300.0].sum() > 0
    assert sum(by_metric.values()) == _COPIES.sum()


def test_unknown_changes_are_left_out_of_the_welfare_counts() -> None:
    def panel(incomes: list[float | None]) -> PanelOutput:
        return PanelOutput(
            table=pa.table(
                {
                    "household_id": [1, 2, 3],
                    "year": [2026] * 3,
                    "region_code": ["11"] * 3,
                    "disposable_income": pa.array(incomes, type=pa.float64()),
                }
            ),
            metadata={},
        )

    result = compute_welfare_indicators(
        panel([100.0, 100.0, 100.0]),
        panel([101.0, float("nan"), 98.0]),
        WelfareConfig(group_by_decile=False, group_by_region=True),
    )
    values = {key[-1]: value for key, value in _values(result).items()}
    counts = [values[m] for m in ("winner_count", "loser_count", "neutral_count")]
    assert counts == [1, 1, 0]


def test_template_deciles_cover_the_whole_population() -> None:
    policy = CarbonTaxParameters(
        rate_schedule={2026: 100.0},
        covered_categories=("transport_fuel", "heating_fuel", "natural_gas"),
        redistribution_type="lump_sum",
    )
    result = compute_carbon_tax(_population(False), policy, household_fuel_emission_index(2026), 2026)
    deciles = aggregate_by_decile(result)
    assert sum(deciles.household_count) == _COPIES.sum()
    assert sum(deciles.total_tax_burden) == pytest.approx(result.total_revenue)
    assert sum(deciles.total_net_impact) == pytest.approx(0.0, abs=1e-6)
    for mean, total, count in zip(
        deciles.mean_tax_burden, deciles.total_tax_burden, deciles.household_count, strict=True
    ):
        assert mean == pytest.approx(total / count)


@pytest.mark.parametrize("covered", [(), ("natural_gas",)])
def test_total_emissions_cannot_be_taxed_by_fuel(covered: tuple[str, ...]) -> None:
    policy = CarbonTaxParameters(rate_schedule={2026: 100.0}, covered_categories=covered)
    with pytest.raises(ValueError, match="emissions by fuel"):
        compute_carbon_tax(_population(False), policy, household_fuel_emission_index(2026), 2026)


@pytest.mark.parametrize(
    ("values", "weights", "expected"),
    [
        ([1, 2, 3, 4], [1, 1, 1, 1], 2.5),
        ([1, 2, 3], [1, 1, 5], 3.0),
        ([9, 1, 2], [0, 1, 1], 1.5),
        ([1, 2], [0, 0], None),
    ],
)
def test_weighted_median(values: list[float], weights: list[float], expected: float | None) -> None:
    assert weighted_median(np.array(values, float), np.array(weights, float)) == expected


def test_a_row_that_stands_for_nobody_is_ignored() -> None:
    table = pa.table({"g": [1, 1], "x": [1e9, 5.0], WEIGHT_COLUMN: [0.0, 2.0]})
    row = aggregate_field(table, ["g"], "x").to_pylist()[0]
    assert (row["x_max"], row["x_min"], row["x_mean"], row["x_count"]) == (5.0, 5.0, 5.0, 2)


def test_weight_is_not_reported_as_a_result() -> None:
    result = compute_distributional_indicators(_panel(False, 50.0, ""), DistributionalConfig())
    assert WEIGHT_COLUMN not in {indicator.field_name for indicator in result.indicators}


def test_equal_weights_give_equal_tenths_and_equal_incomes_stay_together() -> None:
    assert weighted_deciles(np.arange(10.0), np.full(10, 2_947_840.0)).tolist() == list(range(1, 11))
    tied = weighted_deciles(np.array([1.0, 1.0, 1.0, 5.0]), np.ones(4))
    assert len(set(tied[:3].tolist())) == 1


@pytest.mark.parametrize("bad", [None, -1.0, float("nan"), float("inf")])
def test_an_unusable_weight_is_refused(bad: float | None) -> None:
    table = pa.table({WEIGHT_COLUMN: pa.array([1.0, bad], type=pa.float64())})
    with pytest.raises(ValueError, match="household_weight"):
        household_weights(table)


def test_fiscal_benchmark_covers_the_whole_population(tmp_path: Path) -> None:
    panel = _panel(False, 100.0, "")
    revenue = float(panel.table.column("carbon_tax").to_numpy() @ _COPIES)
    reference = tmp_path / "references.yaml"
    reference.write_text(
        yaml.safe_dump(
            {"fiscal_aggregates": {"revenue": {"value": revenue, "tolerance": 1e-9, "source": "test"}}}
        ),
        encoding="utf-8",
    )
    results = run_benchmark_suite(panel, reference).results
    assert [(r.metric_name, r.passed) for r in results if r.metric_name == "revenue"] == [("revenue", True)]


def test_decision_counts_are_households() -> None:
    chosen = pa.array(["keep", "switch", "keep", "other"])
    counts = _count_alternatives(chosen, ["keep", "switch"], np.array([10.0, 5.0, 1.0, 7.0]))
    assert counts == {"keep": 11, "switch": 5}


def test_two_policies_keep_one_weight_and_one_income() -> None:
    policy = CarbonTaxParameters(
        rate_schedule={2026: 50.0},
        covered_categories=("transport_fuel", "heating_fuel", "natural_gas"),
    )
    population = _population(False)
    households, _ = simulate_household_carbon_tax(population, policy, 2026)
    result = ComputationResult(output_fields=households, adapter_version="test", period=2026)
    portfolio = PolicyPortfolio(
        name="two-taxes",
        policies=tuple(
            PolicyConfig(policy_type=PolicyType.CARBON_TAX, policy=policy, name=name) for name in "ab"
        ),
    )
    merged = _merge_policy_results([result, result], portfolio)
    names = merged.column_names
    assert [n for n in names if n.endswith((WEIGHT_COLUMN, "income")) and "disposable" not in n] == [
        "income",
        WEIGHT_COLUMN,
    ]
    assert {"carbon_tax_0_carbon_tax", "carbon_tax_1_carbon_tax"} <= set(names)
    assert merged.column(WEIGHT_COLUMN).to_pylist() == population.column(WEIGHT_COLUMN).to_pylist()
    left = np.asarray(merged.column("disposable_income"))
    paid = 2 * np.asarray(households.column("carbon_tax"))
    assert left == pytest.approx(np.asarray(population.column("income")) - paid)

    richer = households.set_column(
        households.schema.get_field_index("income"),
        "income",
        pc.add(households.column("income"), 1.0),
    )
    other = ComputationResult(output_fields=richer, adapter_version="test", period=2026)
    with pytest.raises(PortfolioComputationStepError, match="another 'income'"):
        _merge_policy_results([result, other], portfolio)


@pytest.mark.parametrize(
    "policy",
    [
        CarbonTaxParameters(rate_schedule={2026: 50.0}, income_weights={"decile_1": 0.5}),
        CarbonTaxParameters(
            rate_schedule={2026: 50.0},
            thresholds=({"name": "progressive_rate_multipliers", "decile_1": 0.5},),
        ),
        RebateParameters(rate_schedule={2026: 50.0}),
        RebateParameters(rate_schedule={2026: 50.0}, rebate_type="lump_sum"),
    ],
)
def test_a_saved_policy_is_read_back_unchanged(tmp_path: Path, policy: PolicyParameters) -> None:
    portfolio = PolicyPortfolio(name="one", policies=(PolicyConfig(policy=policy, name="a"),))
    registry = ScenarioRegistry(tmp_path)
    registry.save(portfolio, "one")
    assert registry.get("one") == portfolio
