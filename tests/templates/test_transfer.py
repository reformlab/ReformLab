# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A targeted aid or levy: any rule that its format can say, on amounts counted by hand."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow.parquet as pq
import pytest

from reformlab.data.weights import household_weights, numbers
from reformlab.indicators import effects, payments, state_budget
from reformlab.interfaces.api import (
    ScenarioConfig,
    SimulationResult,
    compare_with_current_law,
    create_adapter,
    load_population,
    resolve_policy,
    run_policy_set,
    run_scenario,
)
from reformlab.rules.situations import Situations
from reformlab.templates.exceptions import PolicyError
from reformlab.templates.household_policies import POLICIES
from reformlab.templates.policy_format import policy_from_dict
from reformlab.templates.portfolios.portfolio import PolicyPortfolio
from reformlab.templates.schema import PolicyConfig, TransferParameters
from reformlab.templates.sensitivity import concerning, household_sensitivity
from reformlab.templates.transfer import SAME_HOUSEHOLDS, simulate_transfer
from reformlab.text import Refusal
from tests.tax_households import tax_households

_TYPES_2019 = Path(__file__).resolve().parents[2] / "data/populations/fr-types-2019/data.parquet"

# Five rows that stand for 200 households each: what they receive or pay is easy to count
_HOMES = """household_id,household_weight,income,consumption_units,tenure,persons,\
energy_heating_fuel,energy_natural_gas
1,200,8000,1,tenant,1,0,1000
2,200,16500,1.5,owner,2,1000,0
3,200,25800,2,tenant,4,2000,500
4,200,26000,2,owner,4,0,2000
5,200,60000,1.5,owner,2,0,0
"""


@pytest.fixture()
def homes(tmp_path: Path) -> Path:
    path = tmp_path / "homes.csv"
    path.write_text(_HOMES, encoding="utf-8")
    return path


def simulated(population: Path, policy: dict[str, Any], *years: int) -> SimulationResult:
    first, last = (years[0], years[-1]) if years else (2026, 2026)
    scenario = ScenarioConfig("rules", policy, first, last, population, policy_type="transfer")
    return compare_with_current_law(run_scenario(scenario), population_path=population)


def amounts(result: SimulationResult, column: str = "transfer") -> list[float]:
    assert result.panel_output is not None
    return list(numbers(result.panel_output.table, column).round(9).tolist())


# The proofs that the format is general, written before the code

_UNDER = [{"per_unit": {"below": ceiling}} for ceiling in (5700, 6800, 7850, 11000)]
_BANDS = [f"band {i}" for i in range(1, 5)]
_VOUCHER_OF_2025: dict[str, Any] = {
    "values": [{"name": "per_unit", "column": "tax_income", "of": {"column": "tax_units"}}],
    "classes": {
        "band": [
            *({"name": band, "who": who} for band, who in zip(_BANDS, _UNDER, strict=True)),
            {"name": "above"},
        ],
        "size": [
            {"name": "1 unit", "who": {"tax_units": {"at_most": 1}}},
            {"name": "between 1 and 2", "who": {"tax_units": {"below": 2}}},
            {"name": "2 or more"},
        ],
    },
    "amount": {
        "by": "size",
        "value": {
            size: {"by": "band", "value": {**dict(zip(_BANDS, line, strict=True)), "above": 0}}
            for size, line in {
                "1 unit": (194, 146, 98, 48),
                "between 1 and 2": (240, 176, 113, 63),
                "2 or more": (277, 202, 126, 76),
            }.items()
        },
    },
}


def test_the_energy_voucher_of_2025_can_be_written_as_rules() -> None:
    """The same amount for each of 200,000 households, so the same households and the same cost."""
    households = load_population(_TYPES_2019).tables["default"]
    voucher = policy_from_dict({"rate_schedule": {2026: 1}}, "energy_voucher")
    rules = policy_from_dict(_VOUCHER_OF_2025, "transfer")
    of_law, _ = POLICIES["energy_voucher"].formula(households, voucher, 2026)  # type: ignore[misc]
    of_rules, _ = POLICIES["transfer"].formula(households, rules, 2026)  # type: ignore[misc]

    for ours, theirs in {
        "transfer": "energy_voucher",
        "transfer_concerned": "energy_voucher_households",
        "disposable_income": "disposable_income",
    }.items():
        assert np.array_equal(numbers(of_rules, ours), numbers(of_law, theirs))
    # All its lines are used: twelve amounts, and nothing for the others
    assert len(np.unique(numbers(of_rules, "transfer"))) == 13
    assert numbers(of_rules, "transfer") @ household_weights(households) > 5e8


def test_an_aid_falls_as_income_rises_and_stops_at_a_ceiling(homes: Path) -> None:
    """300 EUR up to 10,000 EUR by unit, then 10% less of what is above, and nothing from 12,950 EUR."""
    result = simulated(
        homes,
        {
            "values": [{"name": "per_unit", "column": "income", "of": {"column": "consumption_units"}}],
            "who": {"per_unit": {"below": 12950}},
            "amount": {
                "value": 300,
                "minus": {"value": 0.1, "times": {"value": "per_unit", "minus": 10000}},
                "at_most": 300,
                "at_least": 0,
            },
        },
    )
    # By unit: 8,000, 11,000, 12,900, 13,000 and 40,000
    assert amounts(result) == [300, 200, 10, 0, 0]
    assert amounts(result, "transfer_concerned") == [1, 1, 1, 0, 0]
    assert state_budget(result.by_group()).to_pylist() == [
        {"year": 2026, "received": 0, "paid_transfer": -102_000, "change": -102_000}
    ]


def test_an_aid_is_a_share_of_the_bill_with_a_maximum_that_some_do_not_claim(homes: Path) -> None:
    """25% of the bill, 400 EUR at most. Bills: 900, 1,100, 2,650, 1,800 and 0 EUR."""
    result = simulated(
        homes,
        {
            "values": [
                {
                    "name": "bill",
                    "column": "energy_heating_fuel",
                    "times": 1.1,
                    "plus": {"column": "energy_natural_gas", "times": 0.9},
                },
            ],
            "amount": {"value": 0.25, "times": "bill", "at_most": 400},
            "take_up": {"by": "tenure", "value": {"owner": 0.6, "tenant": 0.8}},
        },
    )
    # 225, 275, 400, 400 and 0 for those who claim it: each household counts with what it can expect
    assert amounts(result) == [180, 165, 320, 240, 0]
    assert amounts(result, "transfer_concerned") == [1, 1, 1, 1, 0]
    assert amounts(result, "transfer_receivers") == [0.8, 0.6, 0.8, 0.6, 0]
    everyone = effects(result.by_group()).to_pylist()[0]
    # 160 + 120 + 160 + 120 of 800 households entitled, and 181,000 EUR for the 560 of them
    assert (everyone["winners"], everyone["losers"]) == (560, 0)
    assert everyone["mean_gain"] == pytest.approx(181_000 / 560)
    assert payments(result.by_group()).to_pylist() == [{"year": 2026, "transfer": 181_000}]


def test_a_levy_is_paid_by_households_and_changes_with_the_year(homes: Path) -> None:
    """On those above 12,950 EUR by unit: 50 EUR for each person in 2026, then 1% of the income."""
    result = simulated(
        homes,
        {
            "paid_by": "households",
            "values": [{"name": "per_unit", "column": "income", "of": {"column": "consumption_units"}}],
            "who": {"per_unit": {"above": 12950}},
            "amount": {
                "by": "year",
                "value": {
                    "2026": {"column": "persons", "times": 50},
                    "2027": {"column": "income", "times": 0.01},
                },
            },
        },
        2026,
        2027,
    )
    assert amounts(result, "transfer_levy") == [0, 0, 0, 200, 100, 0, 0, 0, 260, 600]
    assert amounts(result, "disposable_income")[3:5] == [25_800, 59_900]
    budget = state_budget(result.by_group())
    assert budget["received"].to_pylist() == budget["change"].to_pylist() == [60_000, 172_000]
    everyone = [row for row in effects(result.by_group()).to_pylist() if row["decile"] == 0]
    assert [(row["winners"], row["losers"]) for row in everyone] == [(0, 400), (0, 400)]


# One test for each rule of the format


@pytest.mark.parametrize(
    ("policy", "expected"),
    [
        ({"amount": 100}, [100, 100, 100, 100, 100]),
        # Who
        ({"amount": 100, "who": {"tenure": ["tenant"], "persons": [1, 2]}}, [100, 0, 0, 0, 0]),
        ({"amount": 100, "who": {"persons": {"at_least": 2, "below": 4}}}, [0, 100, 0, 0, 100]),
        ({"amount": 100, "who": {"persons": {"above": 2, "at_most": 4}}}, [0, 0, 100, 100, 0]),
        # A ceiling that depends on the size: 9,000 EUR for each consumption unit
        (
            {"amount": 100, "who": {"income": {"at_most": {"column": "consumption_units", "times": 9000}}}},
            [100, 0, 0, 0, 0],
        ),
        ({"amount": 100, "who": {"income_decile": {"at_most": 4}}}, [100, 100, 0, 0, 0]),
        # How much: with ten numbers, one for each tenth. Each row here is two of them, the first one counts
        ({"amount": [*range(10, 101, 10)]}, [10, 30, 50, 70, 90]),
        (
            {"amount": {"by": "tenure", "value": {"owner": 1, "tenant": {"column": "persons"}}}},
            [1, 1, 4, 1, 1],
        ),
        (
            {"amount": {"column": "income", "times": 0.01, "at_least": 100, "at_most": 300}},
            [100, 165, 258, 260, 300],
        ),
        # 2% of the income, less 100 EUR for each person and never below 0
        (
            {"amount": {"column": "income", "times": 0.02, "minus": {"column": "persons", "times": 100}}},
            [60, 130, 116, 120, 1000],
        ),
        ({"amount": {"value": 600, "of": {"column": "persons"}}}, [600, 300, 150, 150, 300]),
        # A named share of another named number, and a group made from conditions
        (
            {
                "values": [
                    {"name": "flat", "value": 200, "unit": "EUR"},
                    {
                        "name": "part",
                        "value": 25,
                        "unit": {"en": "% of the flat amount", "fr": "% du montant fixe"},
                        "percent_of": "flat",
                    },
                    {"name": "all", "value": 100, "unit": {"en": "% of it", "fr": "% de celui-ci"}},
                ],
                "classes": {
                    "home": [{"name": "large", "who": {"persons": {"at_least": 4}}}, {"name": "small"}]
                },
                "who": {"home": ["large"]},
                "amount": "part",
                "take_up": "all",
            },
            [0, 0, 50, 50, 0],
        ),
    ],
)
def test_who_receives_how_much(homes: Path, policy: dict[str, Any], expected: list[float]) -> None:
    assert amounts(simulated(homes, policy)) == expected


def test_a_value_is_computed_once_for_the_same_households(homes: Path) -> None:
    policy = policy_from_dict({"amount": "v8", "values": _each_twice_the_last(8)}, "transfer")
    assert amounts(simulated(homes, {"amount": "v8", "values": _each_twice_the_last(8)})) == [256] * 5
    households = Situations.of({}, np.ones(5))
    policy.rules.amount.read(households)  # type: ignore[attr-defined]
    assert {name: one[0] for name, one in households.known.items()} == {f"v{i}": 2**i for i in range(9)}


def _each_twice_the_last(count: int) -> list[dict[str, Any]]:
    """Values v0 = 1, v1 = v0 + v0, and so on."""
    others = [{"name": f"v{i}", "value": f"v{i - 1}", "plus": f"v{i - 1}"} for i in range(1, count + 1)]
    return [{"name": "v0", "value": 1}, *others]


def _inside_one_another(count: int) -> Any:
    written: Any = 1
    for _ in range(count):
        written = {"value": 1, "times": written}
    return written


@pytest.mark.parametrize(
    ("policy", "place", "why", "pourquoi"),
    [
        ({}, "policy.amount", "does not say how much", "ne dit pas combien"),
        ({"amount": "a lot"}, "policy.amount", "'a lot' is not a number", "n'est pas un nombre"),
        (
            {"amount": {"value": 1, "column": "income"}},
            "policy.amount",
            "'value' or from a 'column'",
            "« value »",
        ),
        ({"amount": {"value": 1, "time": 2}}, "policy.amount", "no 'time'", "pas de « time »"),
        ({"amount": "income"}, "policy.amount", 'write {"column": "income"}', "écrivez {"),
        ({"amount": {"value": {"gas": 1}}}, "policy.amount", "say in 'by'", "dites dans « by »"),
        (
            {"amount": "a", "values": [{"name": "a", "value": "b"}, {"name": "b", "value": 1}]},
            *("policy.values.0", "'b' comes after", "« b » vient après"),
        ),
        ({"amount": _inside_one_another(900)}, "policy.amount", "too long", "trop long"),
        ({"amount": "v13", "values": _each_twice_the_last(13)}, "policy.values.12", "too long", "trop long"),
        ({"amount": [1, 2]}, "policy.amount", "ten tenths", "dix dixièmes"),
        (
            {"amount": {"value": 1, "at_least": 5, "at_most": 2}},
            "policy.amount",
            "above 5 and below 2",
            "dépasse 5",
        ),
        ({"amount": 1, "who": {"income": {}}}, "policy.who", "a lowest limit", "limite basse"),
        ({"amount": 1, "who": {"income": {"above": 5, "at_most": 5}}}, "policy.who", "above 5", "dépasse 5"),
        (
            {"amount": 1, "who": {"tenure": "owner"}},
            "policy.who",
            "the list of the values",
            "la liste des valeurs",
        ),
        ({"amount": 1, "take_up": 1.2}, "policy.take_up", "from 0 to 1", "de 0 à 1"),
        ({"amount": 1, "paid_by": "banks"}, "policy.paid_by", "'banks' does not pay", "ne paie pas"),
        (
            {"amount": 1, "values": [{"name": "x", "value": 1}]},
            "policy",
            "Nothing uses x",
            "Rien n'utilise x",
        ),
        (
            {"amount": 1, "classes": {"g": [{"name": "a", "who": {"persons": [1]}}, {"name": "b"}]}},
            *("policy", "Nothing uses g", "Rien n'utilise g"),
        ),
        ({"amount": 1, "replaces": "purchase_aid"}, "policy.replaces", "is not known", "n'est pas connue"),
        (
            {"amount": 1, "replaces": {"amount": "?"}},
            "policy.replaces",
            "'?' is not a number",
            "n'est pas un nombre",
        ),
        ({"amount": 1, "rate_schedule": {2026: 1}}, "policy.rate_schedule", "left out", "n'en tiendrait pas"),
        (
            {"amount": 1, "variants": [{"name": "v", "label": "v", "source": "s", "set": {"x": 2}}]},
            *("policy.variants.0.set.x", "No value is named x", "Aucune valeur ne s'appelle x"),
        ),
    ],
)
def test_what_cannot_be_read_is_refused_with_its_place(
    policy: dict[str, Any], place: str, why: str, pourquoi: str
) -> None:
    with pytest.raises(PolicyError) as refused:
        policy_from_dict(policy, "transfer")
    assert refused.value.invalid_fields == (place,)
    assert why in refused.value.why.en and pourquoi in refused.value.why.fr
    assert refused.value.fix.en and refused.value.fix.fr


@pytest.mark.parametrize(
    ("policy", "why", "pourquoi"),
    [
        (
            {"amount": {"column": "surface"}},
            "no column surface. It has consumption_units, energy_heating_fuel",
            "pas de colonne surface. Elle a",
        ),
        (
            {"amount": 1, "who": {"tenure": ["Owner"]}},
            "never 'Owner': it can be owner and tenant",
            "ne vaut jamais",
        ),
        ({"amount": 1, "who": {"tenure": {"at_least": 1}}}, "'tenure' holds words", "contient des mots"),
        ({"amount": {"column": "income", "minus": 20_000}}, "below 0 for 2 rows", "sous 0 pour 2 lignes"),
        ({"amount": {"value": 1, "of": {"column": "energy_natural_gas"}}}, "to 2 rows", "à 2 lignes"),
        ({"amount": 1, "take_up": {"column": "persons"}}, "from 0 to 1", "de 0 à 1"),
        ({"amount": {"by": "year", "value": {"2027": 1}}}, "given for year = 2026", "pour year = 2026"),
        (
            {"amount": {"by": "tenure", "value": {"owner": 1}}},
            "given for tenure = tenant",
            "pour tenure = tenant",
        ),
    ],
)
def test_what_a_population_cannot_answer_is_refused(
    homes: Path, policy: dict[str, Any], why: str, pourquoi: str
) -> None:
    with pytest.raises(Refusal) as refused:
        simulated(homes, policy)
    assert why in refused.value.why.en and pourquoi in refused.value.why.fr


def test_an_aid_is_compared_with_the_rules_that_it_replaces(homes: Path) -> None:
    """150 EUR for all in place of 100 EUR for tenants: 50 EUR more for them, 150 EUR more for the others."""
    result = simulated(homes, {"amount": 150, "replaces": {"amount": 100, "who": {"tenure": ["tenant"]}}})
    assert amounts(result, "current_law_transfer") == [100, 0, 100, 0, 0]
    assert state_budget(result.by_group()).to_pylist() == [
        {
            "year": 2026,
            "received": 0,
            "paid_transfer": -150_000,
            "replaced_transfer": 40_000,
            "change": -110_000,
        }
    ]
    keys = {entry["key"] for entry in result.manifest.assumptions}
    assert "transfer.replaces" not in keys  # nothing is said to add to the law
    alone = simulated(homes, {"amount": 150})
    assert state_budget(alone.by_group())["change"].to_pylist() == [-150_000]
    assert "transfer.replaces" in {entry["key"] for entry in alone.manifest.assumptions}


def test_the_voucher_of_2025_replaced_by_itself_changes_nothing() -> None:
    result = simulated(_TYPES_2019, _VOUCHER_OF_2025 | {"replaces": "energy_voucher"})
    budget = state_budget(result.by_group(), {"transfer", "energy_voucher"}).to_pylist()[0]
    assert (
        budget["paid_transfer"] == pytest.approx(-budget["replaced_energy_voucher"]) and budget["change"] == 0
    )
    everyone = effects(result.by_group()).to_pylist()[0]
    assert (everyone["winners"], everyone["losers"]) == (0, 0)


def test_two_aids_that_some_do_not_claim(homes: Path) -> None:
    """50 EUR claimed by 60%, and 100 EUR paid by 30%: 30% lose 50 EUR, 30% gain 50 EUR, 40% see nothing."""
    aid = PolicyConfig(policy_from_dict({"amount": 50, "take_up": 0.6}, "transfer"), "aid")
    levy = {"amount": 100, "take_up": 0.3, "paid_by": "households"}
    portfolio = PolicyPortfolio("both", (aid, PolicyConfig(policy_from_dict(levy, "transfer"), "levy")))
    result = run_policy_set(
        portfolio, create_adapter(), start_year=2026, end_year=2026, population_path=homes
    )
    result = compare_with_current_law(result, population_path=homes)

    everyone = effects(result.by_group()).to_pylist()[0]
    assert (everyone["winners"], everyone["losers"]) == (300, 300)
    assert (everyone["mean_gain"], everyone["mean_loss"]) == (pytest.approx(50), pytest.approx(50))
    assert everyone["mean_effect"] == pytest.approx(30 - 30)
    assert state_budget(result.by_group()).to_pylist() == [
        {"year": 2026, "received": 30_000, "paid_transfer_1": -30_000, "change": 0}
    ]
    bands = result.view("distribution", bands=(-100, 100, 50)).table.to_pylist()
    assert [(row["from"], row["households"]) for row in bands if row["households"]] == [
        *((-100, 300), (0, 400), (50, 300)),
    ]
    # Who claims both changes these numbers: the assumption is said, and it is not for one aid alone
    said_of = {entry["key"]: entry["value"] for entry in result.manifest.assumptions}
    assert said_of["transfer.same_households"]["en"] == SAME_HOUSEHOLDS.en
    one = simulated(homes, {"amount": 50, "take_up": 0.6})
    assert "transfer.same_households" not in {entry["key"] for entry in one.manifest.assumptions}


def test_its_own_assumptions_make_a_range(homes: Path) -> None:
    policy = policy_from_dict(
        {
            "values": [{"name": "claims", "value": 80, "unit": "%", "source": "a survey"}],
            "amount": {"by": "year", "value": {"2026": 100, "2027": 200}},
            "take_up": "claims",
            "variants": [{"name": "few", "label": "Half", "source": "assumption", "set": {"claims": 50}}],
        },
        "transfer",
    )
    households = load_population(homes).tables["default"]
    results = household_sensitivity(households, [policy], [2026, 2027], concerning((), [policy]))
    assert [[one.budget for one in results[year]] for year in (2026, 2027)] == [
        [-80_000, -50_000],
        [-160_000, -100_000],
    ]
    assert [one.paid for one in results[2026]] == [{"transfer": 80_000}, {"transfer": 50_000}]
    # A number that has a source is not an assumption, until another one takes its place
    _, assumed = simulate_transfer(households, policy, 2026)
    assert "transfer.take_up" not in assumed
    changed = resolve_policy(ScenarioConfig("aid-high-energy-bills", {"values.claims": 40}, 2026, 2026))
    assert isinstance(changed, TransferParameters)
    assert changed.values[-1]["value"] == 40 and len(changed.values) == 6


def test_an_aid_can_be_given_to_tax_households(tmp_path: Path) -> None:
    """The nine families of the report on the tax cut of 2020: 100 EUR under 20,000 EUR for each part."""
    families = tax_households()
    path = tmp_path / "families.parquet"
    pq.write_table(families, path)
    policy = {"amount": 100, "who": {"income": {"below": {"column": "tax_parts", "times": 20_000}}}}
    result = simulated(path, policy)
    under = zip(families["income"].to_pylist(), families["tax_parts"].to_pylist(), strict=True)
    expected = [100 if income < 20_000 * parts else 0 for income, parts in under]
    assert amounts(result) == expected and 0 < sum(expected) < 900


def test_the_examples_of_the_documentation_are_read() -> None:
    """Each JSON example of the page is a whole request, or the parameters of a policy."""
    page = (Path(__file__).resolve().parents[2] / "docs/src/content/docs/api-reference.mdx").read_text()
    section = page.split("## A targeted aid or levy")[1].split("\n## ")[0]
    examples = [json.loads(block.split("```")[0]) for block in section.split("```json")[1:]]
    assert len(examples) == 6
    for example in examples:
        given = example["policies"][0]["extra_params"] if "policies" in example else example
        assert isinstance(policy_from_dict(given, "transfer"), TransferParameters)
