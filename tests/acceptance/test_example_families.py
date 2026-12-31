# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Example families through the real server and the real law: the route, and the tool of the assistant."""

from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.acceptance.test_screen_answers import FIXTURES, check_recorded_answers
from tests.assistant import ask

pytestmark = pytest.mark.usefixtures("api")

_PARENTS = {"adults": [{"age": 35}, {"age": 33}], "children": [5, 8], "rent": 600}
_ALONE = {"adults": [{"wage": 1867.02}], "rent": 400}
_RSA = {"rsa_base": 716.859}  # 10 % more


def test_a_rise_of_the_rsa_goes_to_those_who_receive_it(api: TestClient) -> None:
    request = {"families": [_PARENTS, _ALONE], "changes": _RSA, "vary": "wage"}
    answer = api.post("/api/families", json=request)
    assert answer.status_code == 200, answer.text
    found = answer.json()
    parents, alone = ({name: values[rank] for name, values in found["described"].items()} for rank in (0, 1))

    # By hand: 651.69 x 2.1 for four persons, less 16.5 % of the amount for three, less the family allowances
    # before the CRDS
    for base, line in ((651.69, "rsa"), (716.859, "rsa_after")):
        assert parents[line] == pytest.approx(base * 2.1 - 0.165 * base * 1.8 - 153.01, abs=0.02)
    assert (parents["housing_aid"], parents["family_allowances"]) == (498, 152.24)
    assert parents["disposable_income_after"] - parents["disposable_income"] == pytest.approx(117.5, abs=0.02)
    assert alone["rsa"] == alone["rsa_after"] == 0
    assert alone["net_wages"] == pytest.approx(1477.93, abs=0.02)  # the net minimum wage of November 2026

    curve = found["curve"]
    assert len(curve["wage"]) == 2 * 61
    assert max(curve["wage"]) == pytest.approx(3 * 1867.02, abs=0.01)
    gains = [
        after - before
        for after, before in zip(curve["disposable_income_after"], curve["disposable_income"], strict=True)
    ]
    assert gains[0] == pytest.approx(117.5, abs=0.02) and gains[60] == 0
    assert found["not_compared"] == [{"lines": [], "because": []}, {"lines": [], "because": []}]
    assert found["remarks"] == []
    assert "openfisca-france" in found["computed_by"] and found["month"] == "2026-11"
    assert api.get("/api/results").json() == [], "nothing is saved"


def test_an_older_disabled_person_does_not_receive_two_minimum_incomes_in_full(api: TestClient) -> None:
    """Article L. 821-1 of the social security code, then article D. 823-16 of the housing code."""
    old, younger = ({"adults": [{"age": age, "disabled": True}], "rent": 900} for age in (70, 40))
    described = api.post("/api/families", json={"families": [old, younger]}).json()["described"]
    assert described["old_age_minimum"] == [1043.59, 0]
    assert described["disability_aid"] == [0, 1041.59]
    assert described["housing_aid"] == [13, 308]  # the aid only falls with the rent without the AAH


def test_a_disabled_pensioner_who_works_has_the_range_of_the_two_readings_of_the_law(api: TestClient) -> None:
    """Articles R. 532-3, R. 821-4 and D. 821-9: by hand in ``tests/computation/test_example_families.py``."""
    worker = {"age": 62, "disabled": True, "pension": 600, "wage": 900}
    family = {"adults": [worker], "home": "lodged"}
    without_a_wage = {**family, "adults": [{**worker, "wage": 0}]}
    asked = {"families": [family, without_a_wage], "vary": "wage"}
    found = api.post("/api/families", json=asked).json()
    assert found["described"]["disability_aid"] == [435.07, 441.59]
    together, along = (said["en"] for said in found["remarks"])
    assert "327.07 to 435.07 EUR a month and can be up to 108.00 EUR a month lower along" in together
    assert "Family 2: the disability allowance can be up to 108.00 EUR a month lower along" in along
    assert "not checked with a pension and a wage together" in along
    assert not [name for table in ("described", "curve") for name in found[table] if "lowest" in name]
    assert "disability_aid" in found["not_compared"][0]["lines"]


def test_the_screen_is_tested_on_what_the_server_answers(api: TestClient) -> None:
    """The request is what the screen sends: see ``workflows/example-families.test.tsx`` in its tests."""
    sent = json.loads((FIXTURES / "families-request.json").read_text(encoding="utf-8"))
    check_recorded_answers(api, "families-answers.json", sent=sent)


def test_the_assistant_reads_the_figures_of_the_screen(api: TestClient) -> None:
    form = api.get("/api/families").json()
    asked = ask("example_families")
    assert len(form["parameters"]) == len(asked["changes"]) == 116
    assert {one["name"]: one["in_force"] for one in form["parameters"]} == {
        one["name"]: one["in_force"] for one in asked["changes"]
    }
    assert [text["en"] for text in form["limits"]] == asked["limits"]
    assert all(_is_in_both_languages(form[part]) for part in ("lines", "parameters", "limits"))

    request = {"families": [_ALONE], "changes": {"first_rate": 0.1}, "vary": "rent"}
    screen = api.post("/api/families", json=request).json()
    answer = ask("example_families", **request, show=["housing_aid"])
    shown = {name: values[0] for name, values in screen["described"].items()}
    assert answer["families"] == [
        {
            name: [shown[name], shown[f"{name}_after"]]
            for name in (*form["lines"], "disposable_income")
            if shown[name] or shown[f"{name}_after"]
        }
    ]
    assert answer["curve"]["housing_aid"] == screen["curve"]["housing_aid"]
    assert set(answer["curve"]) == {
        *("family", "rent", "housing_aid", "housing_aid_after"),
        *("disposable_income", "disposable_income_after"),
    }
    assert answer["not_verified"] == [{"lines": [], "because": []}]
    assert "remarks" not in answer


def test_the_answer_says_what_was_never_compared_and_asks_about_a_yearly_wage() -> None:
    parents = {"adults": [{"wage": 1867.02}, {"wage": 22400}], "rent": 700}
    answer = ask("example_families", families=[parents])
    high = "a wage above 3,400 EUR"
    assert answer["not_verified"][0]["because"] == ["two wages", "a wage above the minimum wage", high]
    assert {"net_wages", "activity_bonus", "income_tax"} < set(answer["not_verified"][0]["lines"])
    assert answer["remarks"][0].startswith("Family 1: is 22,400 EUR the income of a month?")


def _is_in_both_languages(value: Any) -> bool:
    if isinstance(value, dict):
        if "en" in value:
            return bool(value["en"] and value["fr"])
        return all(map(_is_in_both_languages, value.values()))
    return all(map(_is_in_both_languages, value)) if isinstance(value, list) else True


@pytest.mark.parametrize(
    ("change", "words"),
    [
        ({"families": [_PARENTS | {"children": [8, 22]}]}, "At 22, a person is not a child here"),
        ({"families": [_PARENTS | {"childs": [8]}]}, "families.0.childs: "),
        ({"families": [{"children": [8]}]}, "A tenant pays a rent, and this one is missing"),
        ({"changes": {"rsa": 700}}, "'rsa' cannot be changed"),
        ({"changes": {"rsa_base": -5}}, "Amount for one person: -5 is out of bounds"),
        ({"vary": "age"}, "'wage', 'rent' or 'children'"),
    ],
)
def test_a_mistake_is_refused_with_its_reason(api: TestClient, change: dict[str, Any], words: str) -> None:
    request = {"families": [_PARENTS]} | change
    refused = api.post("/api/families", json=request)
    assert refused.status_code == 422
    error = refused.json()
    assert _is_in_both_languages(error) and error.keys() == {"what", "why", "fix"}
    assert words in f"{error['what']['en']} {error['why']['en']}"
    assert words in ask("example_families", **request)


def test_a_line_that_does_not_exist_is_refused_before_the_calculation() -> None:
    assert "The curve cannot show 'aspa'" in ask("example_families", families=[_ALONE], show=["aspa"])


def test_a_password_is_needed(api: TestClient) -> None:
    api.headers.pop("Authorization")
    assert api.get("/api/families").status_code == api.post("/api/families", json={}).status_code == 401
