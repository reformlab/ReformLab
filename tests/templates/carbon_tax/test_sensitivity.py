# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Documented variants of the inputs, and the population they are shipped with."""

from __future__ import annotations

import csv
import importlib.util
import json
from dataclasses import asdict
from pathlib import Path

import pyarrow as pa
import pytest

from reformlab.templates.carbon_tax import simulate_household_carbon_tax
from reformlab.templates.schema import CarbonTaxParameters
from reformlab.templates.sensitivity import PriceResponse, Variant, household_sensitivity, load_variants
from reformlab.text import Text

_ROOT = Path(__file__).resolve().parents[3]
_FOLDER = _ROOT / "data" / "populations" / "fr-deciles-2017"
_TEXT = Text.same("test")
_WORDS = asdict(_TEXT)


def _policy(rate: float) -> CarbonTaxParameters:
    return CarbonTaxParameters(
        rate_schedule={2018: rate},
        covered_categories=("transport_fuel", "heating_fuel", "natural_gas"),
    )


_ONE = pa.table({"household_id": [1], "income": [30_000.0], "energy_transport_diesel": [1000.0]})


def test_diesel_has_its_own_emission_factor() -> None:
    households, assumptions = simulate_household_carbon_tax(_ONE, _policy(100.0), 2018)
    assert households.column("carbon_tax")[0].as_py() == pytest.approx(1000 * 2.62 / 1000 * 100)
    assert list(assumptions["emission_factors"]) == ["transport_diesel"]


def test_scale_and_price_response_change_the_tax_as_computed_by_hand() -> None:
    scaled = Variant("less", _TEXT, _TEXT, scale={"energy_transport_diesel": 0.9})
    reacting = Variant(
        "react",
        _TEXT,
        _TEXT,
        price_response={"energy_transport_diesel": PriceResponse(elasticity=-0.5, price=1.2)},
        observed_rate=30.0,
        vat=0.2,
    )
    central, less, react = household_sensitivity(_ONE, [_policy(100.0)], [2018], [scaled, reacting])[2018]
    assert central.revenue == pytest.approx(262.0)
    assert less.revenue == pytest.approx(235.8)
    # (100 - 30) EUR/t x 2.62 kg/L, VAT included, adds 22.0 cents to 1.20 EUR per litre.
    assert react.revenue == pytest.approx(262.0 * (1 + 0.22008 / 1.2) ** -0.5)


def test_two_taxes_add_up_and_households_react_to_what_they_pay_on_each_fuel() -> None:
    population = pa.table(
        {
            "household_id": [1, 2],
            "income": [10_000.0, 50_000.0],
            "energy_transport_diesel": [1000.0, 1000.0],
            "energy_natural_gas": [1000.0, 1000.0],
        }
    )
    on_diesel = CarbonTaxParameters(
        rate_schedule={2018: 100.0},
        covered_categories=("transport_fuel",),
        # The richer half starts at 6
        thresholds=({"name": "progressive_rate_multipliers", "decile_1": 0.5, "decile_6": 1.5},),
    )
    on_both = CarbonTaxParameters(
        rate_schedule={2018: 40.0},
        covered_categories=("transport_fuel", "natural_gas"),
        exemptions=({"category": "natural_gas", "rate_reduction": 0.25},),
        redistribution_type="lump_sum",
    )
    response = PriceResponse(elasticity=-0.5, price=1.0)
    reacting = Variant(
        "react",
        _TEXT,
        _TEXT,
        price_response={
            "energy_transport_diesel": response,
            "energy_natural_gas": response,
        },
    )
    central, react = household_sensitivity(population, [on_diesel, on_both], [2018], [reacting])[2018]

    gas_kg = (
        simulate_household_carbon_tax(
            pa.table({"household_id": [1], "income": [1.0], "energy_natural_gas": [1000.0]}),
            _policy(1000.0),
            2018,
        )[0]
        .column("carbon_tax")[0]
        .as_py()
        / 1000
    )
    # Per tonne: 50 + 40 and 150 + 40 EUR on diesel (2.62 kg per litre), 30 EUR on gas.
    central_tax = [2.62 * 90 + gas_kg * 30, 2.62 * 190 + gas_kg * 30]
    gas_after = gas_kg * 30 * (1 + gas_kg * 30 / 1000) ** -0.5
    tax_after = [2.62 * rate * (1 + 2.62 * rate / 1000) ** -0.5 + gas_after for rate in (90, 190)]
    assert central.revenue == pytest.approx(sum(central_tax))
    assert react.revenue == pytest.approx(sum(tax_after))
    assert react.mean_tax_by_decile[0] == pytest.approx(tax_after[0])
    # Only the second tax is paid back, half to each.
    dividend = (2 * 2.62 * 40 + 2 * gas_kg * 30) / 2
    assert central.mean_effect_by_decile[0] == pytest.approx(dividend - central_tax[0])


def test_means_by_tenth_use_the_weights() -> None:
    population = pa.table(
        {
            "household_id": [1, 2],
            "income": [30_000.0, 30_000.0],
            "household_weight": [3.0, 1.0],
            "energy_transport_diesel": [1000.0, 0.0],
        }
    )
    central = household_sensitivity(population, [_policy(100.0)], [2018], ())[2018][0]
    assert max(central.mean_tax_by_decile) == pytest.approx(262.0 * 3 / 4) == central.mean_tax


def test_ten_factors_apply_to_the_tenths_and_not_to_the_rows() -> None:
    """Twenty households, the richest first: the factor of a tenth changes both of its households."""
    population = pa.table(
        {
            "household_id": range(20),
            "income": [float(20 - row) for row in range(20)],
            "energy_transport_diesel": [1000.0] * 20,
        }
    )
    factors = [tenth / 10 for tenth in range(1, 11)]
    variant = Variant("tenths", _TEXT, _TEXT, scale={"energy_transport_diesel": factors})
    result = household_sensitivity(population, [_policy(100.0)], [2018], [variant])[2018][1]
    assert result.mean_tax_by_decile == pytest.approx([262.0 * factor for factor in factors])


def test_no_reaction_at_the_rate_already_observed() -> None:
    variants = [v for v in load_variants(_FOLDER / "sensitivity.json") if v.price_response]
    central, reacting = household_sensitivity(_ONE, [_policy(30.5)], [2018], variants)[2018]
    assert reacting.revenue == pytest.approx(central.revenue)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"source": {"en": "INSEE", "fr": " "}}, "source is not given in both languages"),
        ({"scale": {}}, "changes nothing"),
        ({"scale": {"energy_coal": 0.5}}, "unknown column"),
    ],
)
def test_an_undocumented_variant_is_refused(tmp_path: Path, change: dict[str, object], message: str) -> None:
    entry = {"name": "x", "label": _WORDS, "source": _WORDS, "scale": {"energy_natural_gas": 0.5}}
    path = tmp_path / "sensitivity.json"
    path.write_text(json.dumps([{**entry, **change}]), encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        load_variants(path)


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"scale": {"energy_transport_diesel": -0.1}}, "negative factor"),
        ({"scale": {"energy_transport_diesel": [1.0] * 9 + [float("nan")]}}, "negative factor"),
        ({"scale": {"energy_transport_diesel": [0.5, 1.0]}}, "1 or 10 factors"),
        (
            {"price_response": {"energy_transport_diesel": {"elasticity": -0.5, "price": 0}}},
            "price above 0",
        ),
    ],
)
def test_an_impossible_variant_is_refused(tmp_path: Path, change: dict[str, object], reason: str) -> None:
    path = tmp_path / "sensitivity.json"
    path.write_text(json.dumps([{"name": "x", "label": _WORDS, "source": _WORDS, **change}]))
    with pytest.raises(ValueError, match=reason):
        load_variants(path)


def test_shipped_population_is_what_its_builder_produces() -> None:
    spec = importlib.util.spec_from_file_location(
        "fr_deciles_2017", _ROOT / "examples" / "populations" / "fr_deciles_2017.py"
    )
    assert spec is not None and spec.loader is not None
    builder = importlib.util.module_from_spec(spec)
    import sys

    sys.modules[spec.name] = builder  # dataclasses look their module up
    spec.loader.exec_module(builder)

    built = builder.build()
    with (_FOLDER / "data.csv").open(encoding="utf-8") as file:
        shipped = [{k: float(v) for k, v in row.items()} for row in csv.DictReader(file)]
    assert shipped == built.households
    written = json.dumps(built.variants, default=asdict)
    assert json.loads((_FOLDER / "sensitivity.json").read_text(encoding="utf-8")) == json.loads(written)
    assert sum(row["household_weight"] for row in shipped) == pytest.approx(29_478_400)


def test_years_simulated_together_give_what_each_one_gives_alone() -> None:
    policy = CarbonTaxParameters(
        rate_schedule={2018: 100.0, 2019: 50.0, 2020: 100.0}, covered_categories=("transport_fuel",)
    )
    diesel = Variant("diesel", _TEXT, _TEXT, scale={"energy_transport_diesel": 0.9})
    together = household_sensitivity(_ONE, [policy], [2018, 2019, 2020], [diesel])

    assert together[2018] == together[2020] != together[2019]
    for year, results in together.items():
        assert household_sensitivity(_ONE, [policy], [year], [diesel]) == {year: results}
