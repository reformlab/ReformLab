# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""All that the server says to a person is in English and in French, side by side: see ``text.py``.

The answers behind each screen are read from end to end, with those that refuse something. The tests
fail on a sentence in one language only, on a language that is empty or copied from the other, and on
a common word of one language found in the other.
"""

from __future__ import annotations

import io
import json
import re
from collections.abc import Iterator
from dataclasses import asdict
from typing import Any

import pyarrow.csv as pa_csv
import pytest
from fastapi.testclient import TestClient

from reformlab.computation.tax_households import assumptions
from reformlab.server.dependencies import get_result_cache
from tests.acceptance.test_made_population import send_population
from tests.tax_households import tax_households

_ENGLISH = {
    "the",
    "of",
    "and",
    "with",
    "households",
    "is",
    "are",
    "to",
    "for",
    "from",
    "year",
    "years",
    "per",
}
_FRENCH = {"le", "la", "les", "des", "du", "et", "ménages", "par", "une", "est", "pour", "avec", "sur"}
_AS_WRITTEN = {"title", "source", "licence", "published", "file", "url"}  # as their author wrote them
_DATA = {"values", "rows", "only_if"}  # what the table holds: the words for its values come next to them
_TEMPLATE = "carbon-tax-flat-lump-sum-dividend"
_TAX = {
    "name": "mine",
    "policy_type": "carbon_tax",
    "rate_schedule": {"2026": 50.0, "2027": 50.0},
    "covered_categories": ["transport_fuel", "heating_fuel", "natural_gas"],
}
_VOUCHER = {"name": "voucher", "policy_type": "energy_voucher", "rate_schedule": {"2026": 2.0}}
_RUN = {"policies": [_TAX], "start_year": 2026, "end_year": 2026, "population_id": "fr-deciles-2017"}


def _said(content: Any, place: str = "") -> Iterator[tuple[str, Any]]:
    """Go through an answer: each text in two languages, and each sentence that is not one."""
    if isinstance(content, dict) and {"en", "fr"} & content.keys():
        yield place, content
    elif isinstance(content, dict):
        for name, value in content.items():
            yield from _said(value, f"{place}.{name}")
    elif isinstance(content, list):
        for value in content:
            yield from _said(value, place)
    elif isinstance(content, str) and re.search(r"\w+ \w+ \w+", content):
        yield place, content


def _check(content: Any) -> int:
    """Return how many texts the answer has, all in both languages."""
    found = 0
    for place, text in _said(content):
        field = place.split(".")[-1]
        if field in _AS_WRITTEN and isinstance(text, str) or _DATA & {*place.split(".")[-2:]}:
            continue
        assert isinstance(text, dict) and text.keys() == {"en", "fr"}, f"{place} has one language: {text}"
        assert text["en"].strip() and text["fr"].strip(), f"{place} is empty in one language: {text}"
        if field not in _AS_WRITTEN:
            english, french = (set(re.findall(r"[\w-]+", text[name].lower())) for name in ("en", "fr"))
            assert not english & _FRENCH, f"{place}: French in the English {text['en']}"
            assert not french & _ENGLISH, f"{place}: English in the French {text['fr']}"
            assert text["en"] != text["fr"] or len(english) < 3, f"{place} is not translated: {text}"
        found += 1
    return found


@pytest.mark.parametrize(
    ("address", "at_least"),
    [
        ("/api/templates", 14),
        ("/api/populations", 8),
        ("/api/populations/columns", 20),
        ("/api/populations/columns?unit=tax_household", 40),
        ("/api/populations/fr-deciles-2017", 90),
        ("/api/populations/fr-types-2019", 100),
        ("/api/populations/fr-foyers-2019", 80),
        ("/api/populations/fr-foyers-2019/preview", 15),
        ("/api/decisions", 150),
        ("/api/populations/fr-types-2019/preview", 10),
        ("/api/runs/group-columns?population_id=fr-types-2019", 15),
        ("/api/runs/group-columns?population_id=fr-foyers-2019", 15),
    ],
)
def test_what_describes_policies_and_populations(api: TestClient, address: str, at_least: int) -> None:
    answer = api.get(address)
    assert answer.status_code == 200, answer.text
    assert _check(answer.json()) >= at_least


def test_what_describes_a_population_made_from_tables(api: TestClient) -> None:
    example = api.get("/api/populations/example").json()
    assert _check(example["description"]) >= 25
    assert _check(send_population(api, example).json()) >= 90


def test_what_a_run_says(api: TestClient) -> None:
    """Its results, their range, and the assumptions that its manifest keeps."""
    name = {"en": "Carbon tax of 50 €", "fr": "Taxe carbone de 50 €"}
    run = api.post("/api/runs", json={**_RUN, "portfolio_name": name, "decisions": ["car", "heating"]}).json()

    (listed,) = api.get("/api/results").json()
    assert listed["portfolio_name"] == name
    assert _check(listed["population_name"]) == 1
    for kind, at_least in (("effects", 1), ("sensitivity", 20), ("investment", 5)):
        answer = api.post(f"/api/indicators/{kind}", json={"run_id": run["run_id"]}).json()
        for sentence in ("reading", "source"):  # the first is for programs
            answer["metadata"].pop(sentence, None)
        assert _check(answer) >= at_least, kind
    same = {"policies": [_TAX, _TAX]}
    assert _check(api.post("/api/portfolios/validate", json=same).json()) == 1


def test_what_a_run_says_of_an_energy_voucher(api: TestClient) -> None:
    given = {**_RUN, "policies": [_TAX, _VOUCHER], "population_id": "fr-types-2019"}
    run = api.post("/api/runs", json=given).json()["run_id"]
    for kind, at_least in (("effects", 10), ("sensitivity", 24)):
        answer = api.post(f"/api/indicators/{kind}", json={"run_id": run}).json()
        for sentence in ("reading", "source"):
            answer["metadata"].pop(sentence, None)
        assert _check(answer) >= at_least, kind
    result = get_result_cache().get(run)
    assert result is not None
    # Not the emission factors: the title of their source is in French
    kept = [entry for entry in result.manifest.assumptions if "emission_factors" not in entry["key"]]
    assert _check(json.loads(json.dumps(kept, default=asdict))) >= 10


def test_what_the_manifest_says_of_a_reform_of_the_income_tax() -> None:
    said = json.loads(json.dumps(assumptions({"first_rate": 0.11}), default=asdict))
    assert _check(said) == 7


_CUT = {"policy_type": "tax_benefit", "policy": {"changes": {"first_rate": 0.11}}, "start_year": 2019,
        "end_year": 2019, "population_id": "fr-foyers-2019"}  # fmt: skip


def _changes(**changes: float) -> dict[str, Any]:
    return {**_CUT, "policy": {"changes": changes}}


def _declarations(**columns: list[Any]) -> str:
    table = io.BytesIO()
    pa_csv.write_csv(tax_households(**columns), table)
    return table.getvalue().decode()


def _voucher(**values: Any) -> dict[str, Any]:
    return {**_RUN, "policies": [{**_VOUCHER, **values}]}


_NOT_A_TABLE = "household_id,household_weight,income\n1,1,20000\n"
_REFUSED: dict[str, tuple[str, dict[str, Any]]] = {
    "no rate": ("/api/runs", {**_RUN, "end_year": 2030}),
    "a negative rate": ("/api/runs", {**_RUN, "policies": [{**_TAX, "rate_schedule": {"2026": -1}}]}),
    "a policy without a simulation": (
        "/api/runs",
        {**_RUN, "policies": [{"name": "Aid", "policy_type": "subsidy", "rate_schedule": {"2026": 1}}]},
    ),
    "no policy": ("/api/runs", {**_RUN, "policies": []}),
    "a voucher for a population without tax incomes": ("/api/runs", {**_RUN, "policies": [_VOUCHER]}),
    "two vouchers": ("/api/runs", {**_RUN, "policies": [_VOUCHER, _VOUCHER]}),
    "a voucher of 150 times the law": ("/api/runs", _voucher(rate_schedule={"2026": 150})),
    "an amount out of its bounds": (
        "/api/runs",
        _voucher(extra_params={"changes": {"amount_2_3": -1}}),
    ),
    "ceilings in the wrong order": (
        "/api/runs",
        _voucher(extra_params={"changes": {"ceiling_1": 7000}}),
    ),
    "a voucher with an income tax": (
        "/api/runs",
        {
            **_RUN,
            "policies": [
                _VOUCHER,
                {"name": "cut", "policy_type": "tax_benefit", "extra_params": _CUT["policy"]},
            ],
        },
    ),
    "years in the wrong order": ("/api/runs", {**_RUN, "start_year": 2030}),
    "no such population": ("/api/runs", {**_RUN, "population_id": "missing"}),
    "no groups": ("/api/runs", {**_RUN, "group_by": ["colour"]}),
    "purchases too early": (
        "/api/runs",
        {**_RUN, "start_year": 2019, "decisions": ["car", "heating"]},
    ),
    "purchases without cars": (
        "/api/runs",
        {**_RUN, "population_id": "made-up-100", "decisions": ["car", "heating"]},
    ),
    "no such run": ("/api/indicators/effects", {"run_id": "missing"}),
    "one run to compare": ("/api/comparison", {"run_ids": ["missing"]}),
    "a table without energy": ("/api/populations/upload", {"mine.csv": _NOT_A_TABLE}),
    "a table with words": (
        "/api/populations/upload",
        {"mine.csv": _NOT_A_TABLE.replace("income", "income,carbon_emissions").replace("0000", "0000,much")},
    ),
    "tax incomes without their units": (
        "/api/populations/upload",
        {"mine.csv": _NOT_A_TABLE.replace("income", "income,tax_income").replace("0000", "0000,9000")},
    ),
    "another file": ("/api/populations/upload", {"mine.xlsx": "x"}),
    "a wrong password": ("/api/auth/login", {"password": "wrong"}),
    "a reform of the income tax for households": ("/api/runs", {**_CUT, "population_id": "fr-types-2019"}),
    "a carbon tax for tax households": ("/api/runs", {**_RUN, "population_id": "fr-foyers-2019"}),
    "a reform of another year": ("/api/runs", {**_CUT, "start_year": 2026, "end_year": 2026}),
    "a reform of a benefit": ("/api/runs", _changes(rsa=600)),
    "a rate above 1": ("/api/runs", _changes(first_rate=11)),
    "a reform without a change": ("/api/runs", _changes()),
    "a reform with a typing error": ("/api/runs", {**_CUT, "policy": {"rates": {}}}),
    "two reforms": (
        "/api/portfolios",
        {
            "name": "two",
            "policies": [{"name": "cut", "policy_type": "tax_benefit", "extra_params": _CUT["policy"]}] * 2,
        },
    ),
    "declarations without parts": (
        "/api/populations/upload",
        {"mine.csv": _NOT_A_TABLE.replace("income", "income,wages").replace("0000", "0000,1")},
    ),
    "an unknown situation": (
        "/api/populations/upload",
        {"mine.csv": _declarations(situation=["divorced"] * len(tax_households()))},
    ),
    "too many declarants": (
        "/api/populations/upload",
        {"mine.csv": _declarations(over_65=[3] * len(tax_households()))},
    ),
}


@pytest.mark.parametrize("case", _REFUSED)
def test_what_is_refused(api: TestClient, case: str) -> None:
    address, body = _REFUSED[case]
    if address.endswith("upload"):
        answer = api.post(address, files={"file": next(iter(body.items()))})
    else:
        answer = api.post(address, json=body)
    assert 400 <= answer.status_code < 500, answer.text
    assert answer.json().keys() == {"what", "why", "fix"}
    assert _check(answer.json()) == 3
