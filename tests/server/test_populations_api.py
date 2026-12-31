# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Routes of the populations: what the library and the explorer show.

Uploads are in ``tests/acceptance/test_own_table.py``.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

import reformlab.server.routes.populations as routes
from reformlab.population.table import COLUMNS, TAX_HOUSEHOLD_COLUMNS
from tests.populations import HOUSEHOLDS, make_population


@pytest.fixture
def shipped(tmp_path: Path) -> Path:
    return tmp_path / "data" / "populations"


@pytest.fixture
def uploaded(tmp_path: Path) -> Path:
    return tmp_path / ".reformlab" / "uploaded-populations"


@pytest.fixture
def api(client_with_dirs: TestClient, auth_headers: dict[str, str]) -> TestClient:
    client_with_dirs.headers.update(auth_headers)
    return client_with_dirs


@pytest.fixture
def get(api: TestClient) -> Callable[[str], Any]:
    def answer(address: str) -> Any:
        response = api.get(f"/api/populations{address}")
        assert response.status_code == 200, response.text
        return response.json()

    return answer


def _both(words: str) -> dict[str, str]:
    return {"en": words, "fr": f"{words} (fr)"}


RECIPE: dict[str, Any] = {
    "title": _both("France"),
    "description": _both("Invented for this test."),
    "years": [2019],
    "sources": [
        {"id": "S1", "title": "A survey", "url": "https://example.org", "file": None, "sha256": None}
    ],
    "steps": [
        {
            "method": _both("Split"),
            "description": _both("Divide each row"),
            "seed": None,
            "counts": [{"label": _both("Rows added"), "value": 1}],
        }
    ],
    "assumptions": [
        {
            "name": "share",
            "label": _both("Homes with gas"),
            "value": 0.4,
            "unit": _both("share of homes"),
            "range": _both("0.3 to 0.5"),
            "source": None,
            "assumption": _both("No source gives it"),
        }
    ],
    "checks": [
        {
            "name": _both(f"check {i}"),
            "obtained": 10.0,
            "published": 10.0 + i,
            "unit": _both("TWh"),
            "source": _both("S1"),
            "tolerance": 0.05,
            "passed": not i,
            "explanation": _both("Not explained") if i else None,
            "policy": "",
            "ours": False,
        }
        for i in range(2)
    ],
    "warnings": [_both("Averages only.")],
    "values": {"heating": {"gas": _both("gas")}},
}


def test_the_list_gives_the_size_and_origin_of_each_population(
    get: Callable[[str], Any], shipped: Path, uploaded: Path
) -> None:
    make_population(shipped / "france", **RECIPE)
    make_population(uploaded / "mine", title="my table.csv")

    france, mine = get("")["populations"]

    assert (france["id"], france["name"], france["origin"]) == ("france", RECIPE["title"], "bundled")
    assert (france["years"], france["rows"], france["households"]) == ([2019], 2, 40)
    assert (france["checks_passed"], france["checks_total"]) == (1, 2)
    assert france["warnings"] == RECIPE["warnings"]
    assert "sources" not in france
    assert (mine["name"], mine["origin"], mine["years"]) == ("my table.csv", "uploaded", [])


def test_a_population_that_cannot_be_used_is_listed_with_the_reason(
    get: Callable[[str], Any], api: TestClient, shipped: Path
) -> None:
    make_population(shipped / "broken", checks=[{"name": "no figures"}])
    make_population(shipped / "gone").unlink()
    make_population(shipped / "kept")

    items = {item["id"]: item for item in get("")["populations"]}

    assert items["kept"]["problem"] is None
    assert "checks.0.obtained" in items["broken"]["problem"]["why"]["en"]
    assert "no file data.csv" in items["gone"]["problem"]["why"]["en"]
    assert items["gone"]["rows"] is None
    for name in ("broken", "gone"):
        answer = api.get(f"/api/populations/{name}")
        assert answer.status_code == 422
        assert {key: answer.json()[key] for key in ("what", "why", "fix")} == items[name]["problem"]


def test_the_detail_gives_the_whole_recipe(get: Callable[[str], Any], shipped: Path) -> None:
    make_population(shipped / "france", **RECIPE)
    detail = get("/france")
    assert detail["description"] == RECIPE["description"]
    assert detail["sources"][0] | RECIPE["sources"][0] == detail["sources"][0]
    for part in ("steps", "assumptions", "checks", "warnings", "values"):
        assert detail[part] == RECIPE[part]


def test_the_columns_of_a_table_are_described(get: Callable[[str], Any]) -> None:
    columns = get("/columns")
    assert [column["name"] for column in columns] == [column.name for column in COLUMNS]
    assert columns[2] == {
        "name": "income",
        "label": {"en": "Disposable income before the policy", "fr": "Revenu disponible avant la politique"},
        "unit": {"en": "EUR per year", "fr": "€ par an"},
        "rule": {"en": "a number", "fr": "un nombre"},
        "required": True,
        "energy": False,
    }


def test_the_columns_of_a_table_of_tax_households_are_described_too(get: Callable[[str], Any]) -> None:
    columns = get("/columns?unit=tax_household")
    assert [column["name"] for column in columns] == [column.name for column in TAX_HOUSEHOLD_COLUMNS]
    assert [column["name"] for column in columns if not column["required"]] == [
        "gifts",
        "care_home",
        "school_reduction",
        "overseas_reduction",
    ]
    assert columns[4]["label"]["en"] == "Who declares: single, couple or widowed"
    assert columns[4]["rule"] == {"en": "one of these values", "fr": "l'une de ces valeurs"}


def test_rows_are_shown_by_page_and_sorted(get: Callable[[str], Any], shipped: Path) -> None:
    lines = [f"{i},1,{20_000 + i},2" for i in range(150)]
    make_population(shipped / "france", "\n".join([HOUSEHOLDS.splitlines()[0], *lines]), title="France")

    first = get("/france/preview")
    assert (first["name"], first["total_rows"], len(first["rows"])) == ("France", 150, 100)
    assert first["columns"][2] == {
        "name": "income",
        "type": "float",
        "description": {
            "en": "Disposable income before the policy, EUR per year",
            "fr": "Revenu disponible avant la politique, € par an",
        },
    }
    page = get("/france/preview?offset=145&limit=10")
    assert [row["household_id"] for row in page["rows"]] == [145, 146, 147, 148, 149]
    highest = get("/france/preview?sort_by=income&order=desc&limit=2")
    assert [row["income"] for row in highest["rows"]] == [20_149, 20_148]


class TestWeightedPopulation:
    """Four rows that stand for 12 000 households: both counts are given, and checked by hand."""

    @pytest.fixture(autouse=True)
    def population(self, shipped: Path) -> None:
        make_population(
            shipped / "weighted",
            "household_id,household_weight,income,carbon_emissions,region,surface\n"
            "1,1000,20000,1,North,10\n"
            "2,3000,20000,1,North,20\n"
            "3,6000,20000,1,South,30\n"
            "4,2000,20000,1,East,\n",
        )

    def test_the_profile_counts_rows_and_households(self, get: Callable[[str], Any]) -> None:
        columns = {column["name"]: column for column in get("/weighted/profile")["columns"]}

        rows = columns["surface"]["profile"]
        assert (rows["count"], rows["nulls"], rows["mean"], rows["median"]) == (4, 1, 20.0, 20.0)
        surface = columns["surface"]["households"]
        assert (surface["count"], surface["nulls"]) == (12_000, 2_000)
        assert surface["null_pct"] == pytest.approx(100 / 6)
        assert surface["mean"] == pytest.approx((10 * 1000 + 20 * 3000 + 30 * 6000) / 10_000)
        assert surface["std"] == pytest.approx(math.sqrt(45))
        # 4 000 of the 10 000 households with a surface have 20 or less, so the median is 30
        assert surface["median"] == surface["percentiles"]["p50"] == 30
        assert sum(bucket["count"] for bucket in surface["histogram_buckets"]) == 10_000
        assert columns["income"]["households"]["histogram_buckets"] == []  # a single value

        assert columns["region"]["profile"]["value_counts"][0] == {"value": "North", "count": 2}
        assert columns["region"]["households"]["value_counts"] == [
            {"value": "South", "count": 6_000},
            {"value": "North", "count": 4_000},
            {"value": "East", "count": 2_000},
        ]
        assert columns["household_weight"]["households"] is None

    def test_the_crosstab_counts_rows_or_households(self, get: Callable[[str], Any]) -> None:
        def counts(count: str) -> dict[tuple[str, int | None], int]:
            answer = get(f"/weighted/crosstab?col_a=region&col_b=surface&count={count}")
            assert answer["truncated"] is False
            return {(row["region"], row["surface"]): row["region_count"] for row in answer["data"]}

        assert set(counts("rows").values()) == {1}
        assert counts("households") == {
            ("South", 30): 6_000,
            ("North", 20): 3_000,
            ("East", None): 2_000,
            ("North", 10): 1_000,
        }

    def test_a_long_crosstab_says_that_it_is_cut(
        self, get: Callable[[str], Any], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(routes, "CROSSTAB_MAX_COMBINATIONS", 2)
        answer = get("/weighted/crosstab?col_a=region&col_b=surface&count=households")
        assert answer["truncated"] is True
        assert [row["region_count"] for row in answer["data"]] == [6_000, 3_000]

    @pytest.mark.parametrize("address", ["preview?sort_by=age", "crosstab?col_a=age&col_b=region"])
    def test_a_column_that_does_not_exist_is_named(self, api: TestClient, address: str) -> None:
        answer = api.get(f"/api/populations/weighted/{address}")
        assert answer.status_code == 422
        assert "'age'" in answer.json()["what"]["en"] and "surface" in answer.json()["why"]["en"]


@pytest.mark.parametrize(
    "address", ["", "/preview", "/profile", "/crosstab?col_a=a&col_b=b", "/investment-decisions"]
)
def test_an_unknown_population_is_named_everywhere(api: TestClient, address: str) -> None:
    answer = api.get(f"/api/populations/missing{address}")
    assert answer.status_code == 404
    assert "'missing'" in answer.json()["what"]["en"]
    assert answer.json()["fix"]["en"]


def test_only_an_uploaded_population_can_be_deleted(api: TestClient, shipped: Path, uploaded: Path) -> None:
    make_population(shipped / "france")
    make_population(uploaded / "mine")
    statuses = [api.delete(f"/api/populations/{name}").status_code for name in ("france", "mine", "mine")]
    assert statuses == [403, 204, 404]
    assert (shipped / "france" / "data.csv").exists()
    assert not (uploaded / "mine").exists()
