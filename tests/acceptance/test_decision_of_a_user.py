# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A user writes a decision of households, and tests policies on it. The values expected are found by hand."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from io import BytesIO
from math import exp, log
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pa_csv
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient

import reformlab.server.dependencies as deps
from reformlab.governance.replication import import_replication_package, reproduce_from_package
from reformlab.investment import load_example
from reformlab.server.result_store import ResultStore

_REPO = Path(__file__).resolve().parents[2]
_HOMES, _TENTHS = "made-up-homes", "fr-deciles-2017"
_CARS = _REPO / "data" / "populations" / _TENTHS / "decisions" / "car.json"
Row = dict[str, Any]


def _solar_panels() -> dict[str, Any]:
    """The example, for owners only. Each year, 0.192 % take a small installation, and 0.433 % a large one."""
    written = load_example("solar_panels")
    return {**written, "who": {**written["who"], "tenure": ["owner"]}}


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
    fuels = ["transport_fuel", "heating_fuel", "natural_gas"]
    rates = {str(year): rate for year in range(years[0], years[1] + 1)}
    return {"name": "Tax", "policy_type": "carbon_tax", "rate_schedule": rates, "covered_categories": fuels}


def _aid(decision: str, **changes: Any) -> dict[str, Any]:
    """The policy that changes some values of a decision, such as an aid."""
    extra = {"decision": decision, "changes": changes}
    return {"name": f"Aid for {decision}", "policy_type": "purchase_aid", "extra_params": extra}


def test_a_survey_table_can_hold_categories_dates_decimals_and_bytes(api: TestClient) -> None:
    """The columns of a Parquet table made with pandas or R: each groups the choices like the same words."""
    homes = pa_csv.read_csv(_REPO / "tests/fixtures/populations" / _HOMES / "data.csv")
    owner = pc.equal(homes["tenure"], "owner")
    interview = pc.if_else(owner, pa.scalar(date(2026, 3, 1)), pa.scalar(date(2026, 4, 1)))
    word = homes["tenure"]
    others = {
        "category": word.dictionary_encode(),
        "bytes": word.cast(pa.binary()),
        "interview": interview,
        "decimal": pc.if_else(owner, pa.scalar(Decimal("1.5")), pa.scalar(Decimal("2.5"))),
        "no_words": pa.array([b"\xff"] * len(word)),  # bytes that nobody can read make no groups
    }
    for name, values in others.items():
        homes = homes.append_column(name, values)
    for name in ("dwelling", "tenure"):  # those that the decision reads
        homes = homes.set_column(homes.column_names.index(name), name, homes[name].dictionary_encode())
    file = BytesIO()
    pq.write_table(homes, file)
    sent = api.post("/api/populations/upload", files={"file": ("survey.parquet", file.getvalue())})
    assert sent.status_code == 200, sent.text
    asked = {"decisions": [_solar_panels()], "policies": [_aid("solar_panels", small_aid=1000)]}
    run_id = _run(api, sent.json()["id"], **asked)

    def installed(run_id: str, by: str) -> dict[Any, float]:
        chosen = _choices(api, run_id, "solar_panels", group_by=by)
        return {group: row["more"] for (_, option, group), row in chosen.items() if option == "small"}

    as_words = installed(_run(api, _HOMES, **asked), "tenure")
    assert as_words["owner"] > 0
    assert installed(run_id, "category") == installed(run_id, "bytes") == pytest.approx(as_words)
    assert installed(run_id, "interview")["2026-03-01"] == pytest.approx(as_words["owner"])
    assert installed(run_id, "decimal")["1.5"] == pytest.approx(as_words["owner"])
    assert installed(run_id, "decile")[0] == pytest.approx(sum(as_words.values()))
    refused = api.post("/api/indicators/choices", json={"run_id": run_id, "group_by": "no_words"})
    assert refused.status_code != 500 and "no_words" in refused.json()["why"]["en"]


def test_choices_that_cannot_be_saved_are_never_lost_in_silence(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def full(*_: Any) -> None:
        raise OSError("No space left on device")

    monkeypatch.setattr(ResultStore, "save_choices", full)
    answer = _post(api, _HOMES, decisions=[_solar_panels()], policies=[_aid("solar_panels", small_aid=1000)])
    assert answer.status_code == 500
    assert answer.json()["what"]["en"] == "What households choose could not be saved with the run"
    assert "No space left on device" in answer.json()["why"]["fr"]


def test_an_aid_for_solar_panels_moves_the_choice_of_two_houses(api: TestClient) -> None:
    """Without another policy: 1,000 euros for the small installation, and 2,000 for the large one."""
    policy = _aid("solar_panels", small_aid=1000, large_aid=2000)
    run_id = _run(api, _HOMES, decisions=[_solar_panels()], policies=[policy])
    chosen = _choices(api, run_id, "solar_panels")
    options = ("nothing", "small", "large")

    # All together, the 17 houses of 100 owners choose as observed before the aid
    everybody = [chosen["solar_panels", option, 0] for option in options]
    assert [row["before"] for row in everybody] == pytest.approx([0.99375, 0.00192, 0.00433])
    assert sum(row["after"] for row in everybody) == pytest.approx(1)
    assert everybody[0]["weight"] == 1700
    # The year after, those who installed panels do not choose any more
    assert _choices(api, run_id, "solar_panels", 2027)["solar_panels", "small", 0]["weight"] == pytest.approx(
        1700 * 0.99375
    )

    # 6.5 % more are sold when the price, 13,850 euros on average, is 10 % lower
    average = (0.192 * 9 + 0.433 * 16) / (0.192 + 0.433)
    reaction = log(1.065) / (0.1 * average * (1 - 0.00625))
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

    # The State pays the aid of all those who take one. It is not counted in incomes, and the answer says so
    effects = next(row for row in _rows(api, "effects", run_id) if row["year"] == 2026)
    cost = 1700 * (everybody[1]["after"] * 1000 + everybody[2]["after"] * 2000)
    assert effects["aid_cost"] == pytest.approx(cost) == -effects["budget"]
    assert effects["aid_windfall"] == pytest.approx(1700 * (0.00192 * 1000 + 0.00433 * 2000))
    assert effects["aid_cost_lowest"] < cost < effects["aid_cost_highest"]
    # The range and the chart of the budget say the same, for a run with an aid and no other policy
    ranges = [row["budget"] for row in _rows(api, "sensitivity", run_id) if row["year"] == 2026]
    assert (min(ranges), max(ranges)) == pytest.approx(
        (-effects["aid_cost_highest"], -effects["aid_cost_lowest"])
    )
    drawn = api.post("/api/views", json={"run_id": run_id, "view": "budget"}).json()["data"]
    assert (drawn["paid_purchase_aid"][0], drawn["change"][0]) == pytest.approx((-cost, -cost))
    assert effects["mean_effect"] == 0
    about = api.post("/api/indicators/choices", json={"run_id": run_id}).json()["metadata"]
    aid = about["aid"][0]
    more = 1700 * (everybody[1]["after"] + everybody[2]["after"] - 0.00625)
    assert (aid["year"], aid["decision"], aid["paid_by"]) == (2026, "solar_panels", "state")
    assert (aid["cost"][0], aid["more"][0]) == pytest.approx((cost, more))
    assert aid["cost_per_more"][0] == pytest.approx(cost / more)
    assert sum(row["more"] for row in everybody[1:]) == pytest.approx(more)
    assert about["decisions"]["solar_panels"]["options"]["small"]["fr"] == "Petite installation, 3 kWc"
    said = " ".join(text["en"] for text in about["assumptions"])
    assert "nor the aid received" in said and "No carbon tax changes 'Solar panels'" in said


def test_a_choice_of_those_who_took_the_one_before_it(api: TestClient) -> None:
    """Nobody has panels at first. Those who install some then choose: 10 % take a battery, without an aid."""
    battery = {
        "id": "battery",
        "name": "Battery",
        "who": {"panels": ["small", "large"], "battery": ["none"]},
        "start": {"battery": "none"},
        "options": [
            {"id": "without", "name": "No battery"},
            {**_option("with", "price", aid="aid"), "sets": {"battery": "with"}},
        ],
        "sensitivity": "reaction",
        "values": [
            *(_value("with", 10), _value("reaction", -0.2, "log-odds", "reaction")),
            *(_value("price", 6000, "EUR", "cost"), _value("aid", 0, "EUR", "cost")),
        ],
    }
    more = {"decisions": [_solar_panels(), battery], "policies": [_aid("battery", aid=1000)]}
    run_id = _run(api, _HOMES, **more)

    after = 0.1 * exp(0.2) / (0.9 + 0.1 * exp(0.2))
    panels = []  # those of 2026, then those of 2027
    for year in (2026, 2027):
        solar = _choices(api, run_id, "solar_panels", year)
        rows = [solar["solar_panels", size, 0] for size in ("small", "large")]
        panels.append(sum(row["weight"] * row["before"] for row in rows))
    assert panels[0] == pytest.approx(1700 * 0.00625)
    choosing = {2026: panels[0], 2027: panels[0] * 0.9 + panels[1]}
    with_aid = {2026: panels[0], 2027: panels[0] * (1 - after) + panels[1]}
    for year in (2026, 2027):
        chosen = _choices(api, run_id, "battery", year)["battery", "with", 0]
        assert (chosen["before"], chosen["after"]) == pytest.approx((0.1, after))
        assert chosen["weight"] == pytest.approx(choosing[year])
        effects = next(row for row in _rows(api, "effects", run_id) if row["year"] == year)
        assert effects["aid_cost"] == pytest.approx(with_aid[year] * after * 1000)
        assert effects["aid_windfall"] == pytest.approx(choosing[year] * 0.1 * 1000)


def test_the_aid_and_the_tax_add_up_in_the_budget(api: TestClient) -> None:
    """Solar panels change no fuel that is taxed."""
    tax, aid = _tax(100, (2026, 2027)), _aid("solar_panels", small_aid=1000)
    alone = _rows(api, "effects", _run(api, _HOMES, policies=[tax]))
    both = _rows(api, "effects", _run(api, _HOMES, policies=[tax, aid], decisions=[_solar_panels()]))
    for without, with_aid in zip(alone, both, strict=True):
        assert with_aid["budget"] == pytest.approx(without["budget"] - with_aid["aid_cost"])
        assert with_aid["aid_cost"] > with_aid["aid_windfall"] > 0


def test_nobody_burns_less_than_nothing(api: TestClient) -> None:
    """A household would get money from the tax. The unit of the column shows a mistake between kWh and m³."""
    insulation = _solar_panels() | {"id": "insulation", "prices": {"energy_natural_gas": "electricity_price"}}
    text = json.dumps(insulation).replace("energy_electricity", "energy_natural_gas")
    insulation = json.loads(text) | {"start": {"panels": "none"}}
    for value in insulation["values"]:
        if value["name"].endswith("_saved"):
            value["value"] = -5000
    problem = _post(api, _HOMES, decisions=[insulation]).json()
    assert "a household would burn -5,000 m³ per year of 'energy_natural_gas'" in problem["why"]["en"]
    assert "consommerait -5 000 m³ par an".replace(" 000", "\u00a0000") in problem["why"]["fr"]


def test_a_mistake_of_the_policy_is_not_blamed_on_a_variant(api: TestClient) -> None:
    for aid, why in {-500: "'aid' is -500", 9500: "is 9,500 EUR, more than its price, 9,000 EUR"}.items():
        policies = [_aid("solar_panels", small_aid=aid)]
        problem = _post(api, _HOMES, decisions=[_solar_panels()], policies=policies).json()
        assert problem["what"]["en"] == "The decision 'Solar panels' cannot be used"
        assert why in problem["why"]["en"]


def test_a_choice_that_depends_on_the_car_bought_before_it(api: TestClient) -> None:
    """The charging point comes after the car of the population: those who buy one in the year choose too."""
    more = {"decisions": ["car", "heating", _charger()]}
    run_id = _run(api, _TENTHS, policies=[_aid("charger", aid=500)], **more)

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
    more = {"decisions": ["car", "heating", _charger()]}
    run_id = _run(api, _TENTHS, years, policies=[_tax(100, years)], **more)
    by_group = _run(api, _TENTHS, years, policies=[_tax(100, years)], **more, keep="groups")
    effects = _rows(api, "effects", run_id)
    for saved, again in zip(effects, _rows(api, "effects", by_group), strict=True):
        assert again == pytest.approx(saved)

    def paid(rate: float) -> list[float]:
        """What a tax costs once households have reacted to it: nobody reacts to the tax in force."""
        alone = _run(api, _TENTHS, years, policies=[_tax(rate, years)], **more, compare_with="none")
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


def test_what_choices_take_is_said_before_the_run(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    written, limit = _solar_panels()["values"], _value("limit", 5000, "kWh", "barrier")
    under = {**_solar_panels()["who"], "energy_electricity": {"at_most": "limit"}}
    asked = {"population_id": _HOMES, "start_year": 2026, "end_year": 2030, "policies": []}

    def check(**more: Any) -> Any:
        response = api.post("/api/runs/memory-check", json=asked | more)
        assert response.status_code == 200, response.text
        return response.json()

    alone, panels = check(), {"decisions": [_solar_panels()]}
    fits = check(**panels)
    assert not fits["should_warn"] and fits["estimated_gb"] > alone["estimated_gb"]
    with monkeypatch.context() as small:
        small.setattr("reformlab.governance.memory.get_available_memory", lambda: 1000)
        told = check(**panels)
    assert told["what"]["en"] == "This run needs more memory than the server has"
    assert "over 5 years, with what households choose, need about" in told["message"]["en"]
    assert "avec ce que les ménages choisissent, demandent environ" in told["message"]["fr"]
    monkeypatch.setattr("reformlab.governance.memory._LONGEST_MINUTES", 0)
    told = check(**panels)
    assert told["should_warn"] and told["what"]["en"] == "This run would take too long"
    assert "Simulate fewer years" in told["fix"]["en"] and "classes" not in told["fix"]["en"]
    told = check(decisions=[_solar_panels() | {"who": under, "values": [*written, limit]}])
    assert "sort households once, with 'classes'" in told["fix"]["en"]
    assert "une condition sur energy_electricity suit chacun d'eux à part" in told["fix"]["fr"]


@pytest.mark.parametrize("keep", ["households", "groups"])
def test_the_budget_counts_the_aid_of_the_years_left_out(api: TestClient, keep: str) -> None:
    given = {"policies": [_aid("solar_panels", small_aid=1000)], "decisions": [_solar_panels()]}
    runs = [_run(api, _HOMES, (2026, 2032), **given, step_years=step, keep=keep) for step in (1, 5)]
    every, some = (
        {(row["year"], row["metric"]): row["value"] for row in _rows(api, "fiscal", run_id)}
        for run_id in runs
    )
    assert {year for year, _ in some} == {2026, 2031, 2032}
    assert some == pytest.approx({key: every[key] for key in some})
    assert some[2032, "cumulative_cost"] > 6 * some[2032, "cost"] > 0
    deps.get_result_cache().delete(runs[1])  # as when the server starts again
    assert {(row["year"], row["metric"]): row["value"] for row in _rows(api, "fiscal", runs[1])} == some
    compared = api.post("/api/comparison", json={"run_ids": runs})
    assert compared.status_code == 200, compared.text


@pytest.mark.parametrize("step", [1, 5])
def test_a_run_with_such_a_decision_is_done_again_from_its_package(
    api: TestClient, tmp_path: Path, step: int
) -> None:
    last = 2026 + step
    policies = [_tax(100, (2026, last)), _aid("solar_panels", small_aid=1000)]
    run_id = _run(
        api, _HOMES, (2026, last), policies=policies, decisions=[_solar_panels()], step_years=step
    )
    package = tmp_path / "package.zip"
    package.write_bytes(api.get(f"/api/results/{run_id}/export/replication").content)
    households = tmp_path / "uploaded" / _HOMES / "data.csv"
    again = reproduce_from_package(
        import_replication_package(package), deps.get_adapter(), population_path=households
    )
    assert again.differences == ()
    assert again.result is not None and [*again.result.yearly_states] == [2026, last]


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
        (_in("request", policies=[_aid("charger", slow=50)]), "cannot change slow"),
        (_in("request", policies=[_aid("charger", aid=-500)]), "'aid' is -500"),
        (_in("request", policies=[_aid("charger", aid={"value": 5, "for": "all"})]), "has a 'for'"),
        (_in("request", policies=[_aid("boat", aid=500)]), "This population does not have it"),
        (_in("request", start_year=2022, policies=[_tax(100, (2022, 2027))]), "known from 2023"),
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
    name = "boat" if why == "This population does not have it" else "Borne de recharge"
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
