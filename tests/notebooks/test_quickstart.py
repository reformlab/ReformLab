# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The notebook is the guide of the Python API: it runs as it is, and is saved without outputs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

_NOTEBOOK = Path(__file__).resolve().parents[2] / "notebooks" / "quickstart.ipynb"


def test_the_notebook_runs(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.chdir(_NOTEBOOK.parent)
    names: dict[str, Any] = {"__name__": "notebook"}
    for cell in json.loads(_NOTEBOOK.read_text(encoding="utf-8"))["cells"]:
        if cell["cell_type"] == "code":
            assert not cell["outputs"] and cell["execution_count"] is None
            exec(compile("".join(cell["source"]), cell["id"], "exec"), names)

    country, *tenths = [row["mean_effect"] for row in names["by_tenth"]]
    assert country == pytest.approx(sum(tenths) / 10)
    assert tenths[0] > tenths[-1]  # an equal dividend: the lowest incomes gain the most
    assert "same results" in capsys.readouterr().out
