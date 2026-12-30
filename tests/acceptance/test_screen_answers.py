# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The answers that the tests of the screen show are still those of the server.

``frontend/src/__tests__/workflows/both-languages.test.tsx`` opens the screen on answers recorded here. Their
words and figures may change without a new recording, not their form: a field added, removed or that is no
longer a text in two languages. To record them again: ``REFORMLAB_RECORD=1 uv run pytest`` with this file.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

_FILE = Path(__file__).resolve().parents[2] / "frontend/src/__tests__/fixtures/server-answers.json"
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


def test_the_screen_is_tested_on_what_the_server_answers(api: TestClient) -> None:
    template = api.get("/api/templates/carbon-tax-flat-lump-sum-dividend").json()
    policy = template["default_policy"]
    tax = {
        "name": template["name"],
        "policy_type": template["type"],
        **{name: policy[name] for name in ("rate_schedule", "covered_categories")},
    }
    run = api.post(
        "/api/runs",
        json={
            "portfolio_name": {"en": "Carbon tax of the tests", "fr": "Taxe carbone des tests"},
            "policies": [tax],
            "start_year": 2026,
            "end_year": 2027,
            "population_id": "fr-deciles-2017",
            "investment_decisions": True,
        },
    ).json()["run_id"]

    recorded = json.loads(_FILE.read_text(encoding="utf-8"))
    answers = {}
    for request in recorded:
        method, address = request.split(" ", 1)
        body = {"json": {"run_id": run}} if method == "POST" else {}
        answer = api.request(method, address.replace(_RUN_ID, run), **body)
        assert answer.status_code == 200, (request, answer.text)
        answers[request] = json.loads(answer.text.replace(run, _RUN_ID))

    if os.environ.get("REFORMLAB_RECORD"):
        recorded = answers
        lines = [f"{json.dumps(name)}: {json.dumps(answers[name], ensure_ascii=False)}" for name in answers]
        _FILE.write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8")
    for request, answer in answers.items():
        assert _form(recorded[request]) == _form(answer), f"{request}: record it again, see above"
