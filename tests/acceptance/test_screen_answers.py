# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The answers that the tests of the screen show are still those of the server.

``frontend/src/__tests__/workflows/both-languages.test.tsx`` opens the screen on answers recorded here. Their
words and figures may change without a new recording, not their form: a field added, removed or that is no
longer a text in two languages. To record them again: ``REFORMLAB_RECORD=1 uv run pytest`` with this file.
The name of a request ends with what the screen asks about the run, when it asks something.
The answers on a reform of the income tax need the real OpenFisca: the same with
``-m integration tests/computation/test_income_tax_reform.py -k reads_its_effects``.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.acceptance.test_made_population import send_population

FIXTURES = Path(__file__).resolve().parents[2] / "frontend/src/__tests__/fixtures"
_RUN_ID = "run-1"  # what the file calls the run


def _form(answer: Any) -> Any:
    """What an answer is made of, without its words and its figures."""
    if isinstance(answer, dict):
        return (
            "text" if answer.keys() == {"en", "fr"} else {name: _form(part) for name, part in answer.items()}
        )
    if isinstance(answer, list):
        return sorted({json.dumps(_form(part), sort_keys=True) for part in answer})
    return "number" if isinstance(answer, float) else type(answer).__name__.replace("int", "number")


def check_recorded_answers(api: TestClient, name: str, run: str) -> None:
    """Ask the requests of a file again, about this run, and compare the form of the answers."""
    answers = {}
    for request in json.loads((FIXTURES / name).read_text(encoding="utf-8")):
        method, address, *asked = request.split(" ", 2)
        about_run = {"run_id": run, **(json.loads(asked[0]) if asked else {})}
        body = {"json": about_run} if method == "POST" else {}
        answer = api.request(method, address.replace(_RUN_ID, run), **body)
        assert answer.status_code == 200, (request, answer.text)
        answers[request] = json.loads(answer.text.replace(run, _RUN_ID))
    _compare(name, answers)


def _compare(name: str, answers: dict[str, Any]) -> None:
    """Compare the form of these answers with those of a file, or record them."""
    file = FIXTURES / name
    recorded = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}
    if os.environ.get("REFORMLAB_RECORD"):
        recorded = answers
        lines = [f"{json.dumps(name)}: {json.dumps(answers[name], ensure_ascii=False)}" for name in answers]
        file.write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8")
    assert recorded.keys() == answers.keys()
    for request, answer in answers.items():
        assert _form(recorded[request]) == _form(answer), f"{request}: record it again, see above"


def test_the_screen_is_tested_on_what_the_server_answers(api: TestClient) -> None:
    template = api.get("/api/templates/carbon-tax-flat-lump-sum-dividend").json()
    policy = template["default_policy"]
    tax = {
        "name": template["name"],
        "policy_type": template["type"],
        "covered_categories": policy["covered_categories"],
        "rate_schedule": {"2026": 100.0, "2027": 100.0},  # more than today, so that the charts have amounts
    }
    run = api.post(
        "/api/runs",
        json={
            "portfolio_name": {"en": "Carbon tax of the tests", "fr": "Taxe carbone des tests"},
            "policies": [tax],
            "start_year": 2026,
            "end_year": 2027,
            "population_id": "fr-deciles-2017",
            "decisions": ["car", "heating"],
        },
    ).json()["run_id"]

    check_recorded_answers(api, "server-answers.json", run)


@pytest.mark.parametrize("policy", ["voucher", "aid"])
def test_the_screen_is_tested_on_what_the_server_answers_of(api: TestClient, policy: str) -> None:
    """The run is what the screen sends: see ``energy-voucher`` and ``aid-for-a-purchase.test.tsx``."""
    sent = json.loads((FIXTURES / f"{policy}-run.json").read_text(encoding="utf-8"))

    answer = api.post("/api/runs", json=sent)

    check_recorded_answers(api, f"{policy}-answers.json", answer.json()["run_id"])


def test_the_screen_makes_a_population_on_what_the_server_answers(api: TestClient) -> None:
    """See ``make-a-population.test.tsx``."""
    asked = ("/api/populations/example", "/api/populations/columns?unit=household")
    example, columns = (api.get(address).json() for address in asked)

    made = send_population(api, example).json()

    answers = [f"GET {address}" for address in asked]
    _compare(
        "making-answers.json",
        {**dict(zip(answers, (example, columns), strict=True)), "POST /api/populations/build": made},
    )


def test_the_screen_is_tested_on_a_tax_paid_back_with_and_without_an_energy_voucher(api: TestClient) -> None:
    """A tax of 100 EUR given back equally pays households too: what the vouchers cost has its own line."""
    tax = {
        "name": "Carbon tax",
        "policy_type": "carbon_tax",
        "rate_schedule": {"2026": 100},
        "covered_categories": ["transport_fuel", "heating_fuel", "natural_gas"],
        "extra_params": {"redistribution_type": "lump_sum"},
    }
    voucher = {"name": "Voucher", "policy_type": "energy_voucher", "rate_schedule": {"2026": 1}}
    for name, policies in (("tax-paid-back", [tax]), ("tax-paid-back-and-voucher", [tax, voucher])):
        years = {"start_year": 2026, "end_year": 2026}
        answer = api.post("/api/runs", json={"policies": policies, "population_id": "fr-types-2019", **years})

        check_recorded_answers(api, f"{name}-answers.json", answer.json()["run_id"])
