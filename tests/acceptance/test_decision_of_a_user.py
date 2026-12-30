# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A user writes a decision of households, and tests policies on it. The values expected are found by hand."""

from __future__ import annotations

import json
from collections.abc import Callable
from math import exp, log
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

import reformlab.server.dependencies as deps
from reformlab.governance.replication import import_replication_package, reproduce_from_package

_REPO = Path(__file__).resolve().parents[2]
_HOMES, _TENTHS = "made-up-homes", "fr-deciles-2017"
_CARS = _REPO / "data" / "populations" / _TENTHS / "decisions" / "car.json"
Row = dict[str, Any]


def _solar_panels() -> dict[str, Any]:
    written = (_REPO / "examples" / "decisions" / "solar_panels.json").read_text(encoding="utf-8")
    return dict(json.loads(written))


def _value(name: str, value: Any, unit: str = "%", role: str = "chosen") -> dict[str, Any]:
    made_up = {"label": f"The {name}", "unit": unit, "source": "Made up for a test"}
    return {"name": name, "role": role, "value": value, **made_up}


def _option(name: str, price: str, **more: Any) -> dict[str, Any]:
    return {"id": name, "name": name, "share": name, "price": price, "sets": {"charger": name}, **more}


def _charger(**changed: Any) -> dict[str, Any]:
    """A charging point at home: each year, 20 % of those who have an electric car choose one of three."""
    written = {
        "id": "charger",
        "name": {"en": "Charging point", "fr": "Borne de recharge"},
        "who": {"car": ["electric"], "charger": ["none"]},
        "start": {"charger": "none"},
        "rate": "pace",
        "options": [
            {"id": "none", "name": "No charging point"},
            _option("slow", "slow_price"),
            _option("fast", "fast_price", aid="aid"),
        ],
        "sensitivity": "reaction",
        "values": [
            _value("pace", 20, role="owned"),
            *(_value("slow", 30), _value("fast", 10), _value("reaction", -0.5, "log-odds", "reaction")),
            *(_value(name, 1000, "EUR", "cost") for name in ("slow_price", "fast_price")),
            _value("aid", 0, "EUR", "cost"),
        ],
    }
    return {**written, **changed}


def _post(api: TestClient, population: str, years: tuple[int, int] = (2026, 2027), **more: Any) -> Any:
    request = {"population_id": population, "start_year": years[0], "end_year": years[1], **more}
    return api.post("/api/runs", json=request)


def _run(api: TestClient, population: str, years: tuple[int, int] = (2026, 2027), **more: Any) -> str:
    response = _post(api, population, years, **more)
    assert response.status_code == 200, response.text
    return str(response.json()["run_id"])


def _rows(api: TestClient, kind: str, run_id: str, **more: Any) -> list[Row]:
    response = api.post(f"/api/indicators/{kind}", json={"run_id": run_id, **more})
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    return [dict(zip(data, row, strict=True)) for row in zip(*data.values(), strict=True)]


def _choices(api: TestClient, run_id: str, decision: str, year: int = 2026, **more: Any) -> dict[Any, Row]:
    return {
        (row["way"], row["option"], row["group"]): row
        for row in _rows(api, "choices", run_id, **more)
        if (row["decision"], row["year"]) == (decision, year)
    }


def _tax(rate: float, years: tuple[int, int]) -> dict[str, Any]:
    rates = {str(year): rate for year in range(years[0], years[1] + 1)}
    return {"template_name": "carbon-tax-flat-no-redistribution", "policy": {"rate_schedule": rates}}


def test_an_aid_for_solar_panels_moves_the_choice_of_two_houses(api: TestClient) -> None:
    """Without another policy: 1,000 euros for the small installation, and 2,000 for the large one."""
    aid = {"solar_panels": {"small_aid": 1000, "large_aid": 2000}}
    run_id = _run(api, _HOMES, decisions=[_solar_panels()], decision_changes=aid)
    chosen = _choices(api, run_id, "solar_panels")
    options = ("nothing", "small", "large")

    # All together, the 17 houses of 100 owners choose as observed before the aid
    everybody = [chosen["solar_panels", option, 0] for option in options]
    assert [row["before"] for row in everybody] == pytest.approx([0.99244, 0.00233, 0.00523])
    assert sum(row["after"] for row in everybody) == pytest.approx(1)
    assert everybody[0]["weight"] == 1700
    # The year after, those who installed panels do not choose any more
    assert _choices(api, run_id, "solar_panels", 2027)["solar_panels", "small", 0]["weight"] == pytest.approx(
        1700 * 0.99244
    )

    # 6.5 % more are sold when the price, 13,843 euros on average, is 10 % lower
    average = (0.233 * 9 + 0.523 * 16) / (0.233 + 0.523)
    reaction = log(1.065) / (0.1 * average * (1 - 0.00756))
    # In the last tenth, two large houses choose between all. In the first, a house of 70 to 99 m² cannot
    # take the large installation
    for tenth, gains in ((10, {"nothing": 0, "small": 1, "large": 2}), (1, {"nothing": 0, "small": 1})):
        before = {option: chosen["solar_panels", option, tenth]["before"] for option in options}
        odds = {option: before[option] * exp(reaction * gain) for option, gain in gains.items()}
        for option in options:
            expected = odds.get(option, 0) / sum(odds.values())
            assert chosen["solar_panels", option, tenth]["after"] == pytest.approx(expected, rel=1e-9)
    assert chosen["solar_panels", "large", 1]["before"] == 0

    # The same for the groups of another column. Only owners choose
    by_tenure = _choices(api, run_id, "solar_panels", group_by="tenure")
    assert {group for _, _, group in by_tenure} == {"owner"}
    assert by_tenure["solar_panels", "large", "owner"]["after"] == pytest.approx(everybody[2]["after"])

    # The aid is not counted in incomes, and the answer says so
    assert {row["mean_effect"] for row in _rows(api, "effects", run_id)} == {0}
    about = api.post("/api/indicators/choices", json={"run_id": run_id}).json()["metadata"]
    assert about["decisions"]["solar_panels"]["options"]["small"]["fr"] == "Petite installation, 3 kWc"
    said = " ".join(text["en"] for text in about["assumptions"])
    assert "not counted in incomes" in said and "No carbon tax changes 'Solar panels'" in said


def test_a_choice_that_depends_on_the_car_bought_before_it(api: TestClient) -> None:
    """The charging point comes after the car of the population: those who buy one in the year choose too."""
    more = {"investment_decisions": True, "decisions": [_charger()]}
    run_id = _run(api, _TENTHS, decision_changes={"charger": {"aid": 500}}, **more)

    values = {v["name"]: v["value"] for v in json.loads(_CARS.read_text(encoding="utf-8"))["values"]}
    owned = next(r for r in _rows(api, "investment", run_id) if r["equipment"] == "electric_cars")
    assert owned["year"] == 2026
    cars, chargers = _choices(api, run_id, "car"), _choices(api, run_id, "charger")
    for tenth in range(1, 11):
        in_january = electric = owned[f"current_law_d{tenth}"] / 100
        for way in ("new", "used"):
            rate = values[f"{way}_cars_2022"][tenth - 1] / values["cars_2023"][tenth - 1]
            electric += rate * (cars[way, "electric", tenth]["before"] - in_january)
        rows = [chargers["charger", option, tenth] for option in ("none", "slow", "fast")]
        assert [row["weight"] for row in rows] == pytest.approx([2_947_840 * electric * 0.2] * 3)
        # An aid of 500 euros, at 0.5 for 1,000 euros
        odds = [0.6, 0.3, 0.1 * exp(0.25)]
        assert [row["before"] for row in rows] == pytest.approx([0.6, 0.3, 0.1])
        assert [row["after"] for row in rows] == pytest.approx([odd / sum(odds) for odd in odds])


def test_the_effect_is_the_one_without_reaction_plus_the_reaction(api: TestClient) -> None:
    """From 44.6 to 100 euros a tonne, without redistribution."""
    years = (2026, 2030)
    more = {"investment_decisions": True, "decisions": [_charger()]}
    run_id = _run(api, _TENTHS, years, **_tax(100, years), **more)
    by_group = _run(api, _TENTHS, years, **_tax(100, years), **more, keep="groups")
    effects = _rows(api, "effects", run_id)
    for saved, again in zip(effects, _rows(api, "effects", by_group), strict=True):
        assert again == pytest.approx(saved)

    def paid(rate: float) -> list[float]:
        """What a tax costs once households have reacted to it: nobody reacts to the tax in force."""
        alone = _run(api, _TENTHS, years, **_tax(rate, years), **more, compare_with="no_carbon_tax")
        return [-row["mean_effect"] for row in _rows(api, "effects", alone)]

    for row, in_force, new in zip(effects, paid(44.6), paid(100), strict=True):
        assert row["mean_effect_unchanged"] == pytest.approx(-in_force * 55.4 / 44.6)
        assert row["mean_reaction"] == pytest.approx(in_force * 100 / 44.6 - new, abs=1e-6)
        assert row["mean_effect"] == pytest.approx(row["mean_effect_unchanged"] + row["mean_reaction"])
        assert row["mean_reaction"] == 0 if row["year"] == 2026 else row["mean_reaction"] > 0


def test_each_decision_starts_in_its_own_year(api: TestClient) -> None:
    """One known from 2023, the other from 2025, and a third that starts with the run, in 2026."""
    decisions = [
        _charger(id=name, name=name, who={name: ["none"]}, start={name: "none"}, **known)
        for name, known in {
            "from_2023": {"first_year": 2023},
            "from_2025": {"first_year": 2025},
            "from_the_run": {},
        }.items()
    ]
    for decision in decisions:
        name = decision["id"]
        for option in decision["options"][1:]:
            option["sets"] = {name: option["id"]}
        decision["shown"] = {name: {"name": name, "who": {name: ["slow", "fast"]}}}
    run_id = _run(api, _TENTHS, decisions=decisions)
    owned = [(row["equipment"], row["year"], row["policies"]) for row in _rows(api, "investment", run_id)]
    # Each year, 20 % of those who have none choose, and 40 % of them take one
    years = {"from_2023": 3, "from_2025": 1, "from_the_run": 0}  # before 1 January 2026
    for name, year, share in owned:
        assert share == pytest.approx(100 - 100 * (1 - 0.2 * 0.4) ** (years[name] + year - 2026)), name


def test_a_run_with_such_a_decision_is_done_again_from_its_package(api: TestClient, tmp_path: Path) -> None:
    more = {"decisions": [_solar_panels()], "decision_changes": {"solar_panels": {"small_aid": 1000}}}
    run_id = _run(api, _HOMES, **_tax(100, (2026, 2027)), **more)
    package = tmp_path / "package.zip"
    package.write_bytes(api.get(f"/api/results/{run_id}/export/replication").content)
    households = tmp_path / "uploaded" / _HOMES / "data.csv"
    again = reproduce_from_package(
        import_replication_package(package), deps.get_adapter(), population_path=households
    )
    assert again.differences == ()


def _in(part: str, **changed: Any) -> Callable[[dict[str, Any]], None]:
    """Return what changes some words of the second option, or the number of a value."""

    def change(request: dict[str, Any]) -> None:
        (decision,) = request["decisions"]
        if part == "option":
            decision["options"][1].update(changed)
        elif part == "decision":
            decision.update(changed)
        elif part == "request":
            request.update(changed)
        else:
            next(value for value in decision["values"] if value["name"] == part).update(changed)

    return change


@pytest.mark.parametrize(
    ("change", "why"),
    [
        # A number without its source, or a source that no number uses
        (_in("decision", sensitivity=-0.5), "-0.5 has no source"),
        (_in("option", price=0), "Nothing uses the value 'slow_price'"),
        (_in("slow", source=" "), "'slow' has no 'source'"),
        # What nobody can meet, or that nobody knows
        (_in("decision", who={"charger": ["fast"]}), "'charger' holds none"),
        (_in("decision", who={"roof": ["flat"]}), "has no roof"),
        (_in("option", energy={"energy_coal": 1}), "say with 'years' and 'interest'"),
        (_in("decision", rate="speed"), "'value' is 'speed'"),
        (_in("option", colour="red"), "no 'colour' here"),
        (_in("option", only_if={"charger": "none"}), "needs the list of the values"),
        # Impossible numbers
        (_in("pace", value=150), "'rate' is 1.5"),
        (_in("pace", value=-5), "'rate' is -0.05"),
        (_in("pace", value=0), "'rate' is 0"),
        (_in("pace", value=[1, 2, 3]), "there are ten tenths"),
        (_in("pace", value="ten"), "is not a number"),
        (_in("slow", value=95), "add up to 1"),
        (_in("reaction", value=0.5), "must be 0 or less"),
        (_in("option", id="none"), "'none' is twice in 'options'"),
        # What a policy cannot change, or must not
        (_in("request", decision_changes={"charger": {"slow": 50}}), "cannot change slow"),
        (_in("request", decision_changes={"charger": {"aid": -500}}), "'aid' is -500"),
        (_in("request", decision_changes={"heating": {"aid": 500}}), "it is not there"),
        (_in("request", start_year=2022, **_tax(100, (2022, 2027))), "known from 2023"),
    ],
)
def test_a_mistake_is_refused_before_the_run_in_both_languages(
    api: TestClient, change: Callable[[dict[str, Any]], None], why: str
) -> None:
    written = _charger(who={"charger": ["none"]}, first_year=2023)
    request: dict[str, Any] = {"decisions": [written], "start_year": 2026}
    change(request)
    answer = api.post("/api/runs", json={"population_id": _TENTHS, "end_year": 2027, **request})
    assert answer.status_code == 422, answer.text
    problem = answer.json()
    assert why in problem["why"]["en"]
    name = "heating" if "heating" in request.get("decision_changes", {}) else "Borne de recharge"
    assert problem["what"]["fr"] == f"La décision « {name} » ne peut pas être utilisée"
    for text in (problem["what"], problem["why"], problem["fix"]):
        assert text["en"] != text["fr"] and "{'" not in text["en"] + text["fr"]
    assert api.get("/api/results").json() == []


def test_a_variant_that_is_impossible_is_named(api: TestClient) -> None:
    solar = _solar_panels()
    solar["variants"][0]["set"]["more_sales"] = -5
    problem = _post(api, _HOMES, decisions=[solar]).json()
    assert problem["what"]["en"] == (
        "The decision 'Solar panels, Buyers of solar panels react half as much' cannot be used"
    )
    assert "'sales_if_10_percent_cheaper' is -0.05" in problem["why"]["en"]
