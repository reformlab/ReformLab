# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A user makes a population from tables: its checks, what a policy does on it, and every file refused."""

from __future__ import annotations

import copy
import io
import json
import tempfile
import threading
import time
import zipfile
from pathlib import Path
from typing import Any

import psutil
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient

from reformlab.server import dependencies as deps
from reformlab.server import making

Inputs = dict[str, Any]
_FIXTURES = Path(__file__).resolve().parents[2] / "frontend/src/__tests__/fixtures"


@pytest.fixture(autouse=True)
def nothing_is_left(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
    """Whatever is sent, no file of a user stays outside the library."""
    (tmp_path / "temporary").mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "temporary"))
    yield
    assert not list((tmp_path / "temporary").iterdir())


@pytest.fixture()
def example(api: TestClient) -> Inputs:
    answer: Inputs = api.get("/api/populations/example").json()
    return answer


def _files(inputs: Inputs) -> list[Any]:
    description = json.dumps(inputs["description"]).encode()
    tables = [("files", (name, text.encode())) for name, text in inputs["tables"].items()]
    return [("files", ("description.json", description)), *tables]


def send_population(api: TestClient, inputs: Inputs, keep: bool = False) -> Any:
    return api.post("/api/populations/build", files=_files(inputs), data={"keep": str(keep).lower()})


def _with(inputs: Inputs, **changes: Any) -> Inputs:
    return {**inputs, "description": {**inputs["description"], **changes}}


def _in_words(answer: Any) -> str:
    """Return a refusal in English. It must exist in French too, with other words."""
    body = answer.json()
    assert all(body[part]["fr"].strip() and body[part]["fr"] != body[part]["en"] for part in ("what", "fix"))
    return " | ".join(body[part]["en"] for part in ("what", "why", "fix"))


# --- What is made ---------------------------------------------------------------------------------------


def test_the_example_is_made_and_each_line_of_its_tables_is_compared(
    api: TestClient, example: Inputs
) -> None:
    before = api.get("/api/populations").json()
    answer = send_population(api, example)
    made = answer.json()

    assert answer.status_code == 200, made
    assert (made["rows"], made["households"]) == (10_000, 1_800_000)
    tables = {table["table"]: table for table in made["tables"]}
    assert tables.keys() == example["tables"].keys()
    # A table that counts is read in % of all, one of shares in % of its group, and a mean in its unit
    one, *_ = tables["persons.csv"]["lines"]
    assert one["case"] == {"en": "Persons in the home: 1", "fr": "Personnes du logement : 1"}
    assert one["published"] == 620  # as the table writes it, then in % to be compared
    assert (one["in_percent"], one["obtained"]) == pytest.approx((100 * 620 / 1800, 34.44), abs=0.05)
    owners = {line["case"]["en"]: line for line in tables["tenure.csv"]["lines"]}
    assert owners["Persons in the home: 2, Owner or tenant: owner"]["published"] == 70
    assert [line["obtained"] for line in tables["gas.csv"]["lines"]] == pytest.approx([900, 1200, 1500], 1e-4)
    lowest = tables["income.csv"]["lines"][0]["case"]
    assert lowest == {"en": "less than 16,000", "fr": "moins de 16\u00a0000"}
    # The table kept aside did not make the households: this is a check, and not a fit
    assert [name for name, table in tables.items() if not table["used"]] == ["persons_heating.csv"]
    used, aside = made["closeness"]
    assert (used["used"], used["close"], used["compared"]) == (True, 38, 38)
    gaps = [abs(line["gap"]) for line in tables["persons_heating.csv"]["lines"]]
    assert (aside["close"], aside["compared"]) == (sum(gap <= aside["within"] for gap in gaps), 9)
    assert 0 < aside["close"] < 9
    pairs = {tuple(pair["columns"]): (pair["known"], pair["strength"]) for pair in made["pairs"]}
    assert pairs["persons", "tenure"] == ("seen", None)
    assert pairs["income", "heating"] == ("assumed", 0.2)
    assert pairs["persons", "income"] == ("apart", None)
    # In words: those of the file, and the usual ones for the columns that a policy reads
    assert {name for pair in pairs for name in pair} <= made["names"].keys()
    assert made["names"]["persons"]["fr"] == "Personnes du logement"
    assert made["names"]["income"]["fr"] == "Revenu disponible avant la politique"
    # It was only tried
    assert api.get("/api/populations").json() == before


def test_a_population_kept_answers_a_policy_with_the_range_of_its_own_numbers(
    api: TestClient, example: Inputs
) -> None:
    made = send_population(api, example, keep=True).json()
    listed = {one["id"]: one for one in api.get("/api/populations").json()["populations"]}[made["id"]]
    assert (listed["origin"], listed["can_be_changed"], listed["years"]) == ("uploaded", True, [2024])
    assert api.get(f"/api/populations/{made['id']}").json()["tables"] == made["tables"]
    groups = api.get("/api/runs/group-columns", params={"population_id": made["id"]}).json()["columns"]
    called = {one["name"]: one["meaning"]["en"] for one in groups}
    assert called["heating"] == "Heating" and called["persons"] == "Persons in the home"

    policy = {"rate_schedule": {"2024": 100.0}, "covered_categories": ["transport_fuel"]}
    request = {"policy": policy, "template_name": "carbon-tax-flat-no-redistribution", "compare_with": "none"}
    run = api.post(
        "/api/runs", json={**request, "start_year": 2024, "end_year": 2024, "population_id": made["id"]}
    )
    assert run.status_code == 200, run.json()
    asked = {"run_id": run.json()["run_id"], "indicator_type": "sensitivity"}
    found = api.post("/api/indicators/sensitivity", json=asked).json()["data"]
    # 700 litres by car, from 600 to 800: what households lose follows, at 6/7 and 8/7
    revenue = dict(zip(found["variant"], found["revenue"], strict=True))
    assert revenue["petrol_by_car_600"] / revenue["central"] == pytest.approx(6 / 7, rel=0.001)
    assert revenue["petrol_by_car_800"] / revenue["central"] == pytest.approx(8 / 7, rel=0.001)
    # A link that no table shows moves the energy between tenths, and hardly the whole
    assert revenue["income_and_heating_0"] == pytest.approx(revenue["central"], rel=0.02)


def test_what_the_screen_writes_from_pasted_tables_becomes_the_households_of_these_tables(
    api: TestClient,
) -> None:
    """The very files that ``make-a-population.test.tsx`` checks: three tables, an energy and a link."""
    sent = json.loads((_FIXTURES / "making-sent.json").read_text(encoding="utf-8"))
    made = send_population(api, sent, keep=True).json()

    assert [(one["used"], one["close"], one["compared"]) for one in made["closeness"]] == [(True, 17, 17)]
    assert {tuple(one["columns"]): one["strength"] for one in made["pairs"]}["income", "surface"] == 0.2
    lines = pq.read_table(deps.get_population_library().find(made["id"]).data_path).to_pylist()
    flats = [line for line in lines if line["type_of_home"] == "Flat"]
    assert sum(line["household_weight"] for line in lines) == pytest.approx(1_000_000)
    assert sum(line["household_weight"] for line in flats) == pytest.approx(430_000, rel=0.001)
    # 28 % of the flats are under 15,000 EUR a year, and none is just on a limit: 120 of 430 thousand
    assert sum(line["income"] < 15_000 for line in flats) / len(flats) == pytest.approx(120 / 430, abs=0.001)
    small = [line["energy_natural_gas"] for line in lines if line["surface"] == "under 40 m²"]
    assert sum(small) / len(small) == pytest.approx(500, rel=1e-4)
    assert {line["energy_transport_fuel"] for line in lines} == {600}


def test_what_made_a_population_can_be_changed_downloaded_and_sent_again(
    api: TestClient, example: Inputs
) -> None:
    kept = send_population(api, example, keep=True).json()["id"]
    assert api.get(f"/api/populations/{kept}/inputs").json() == example

    archive = api.post("/api/populations/archive", files=_files(example)).content
    with zipfile.ZipFile(io.BytesIO(archive)) as files:
        assert set(files.namelist()) == {"description.yaml", *example["tables"]}
        assert files.read("description.yaml").decode().startswith("id: my-region\ntitle:\n  en: ")
    sent = {"files": ("my region.zip", archive)}
    assert api.post("/api/populations/read", files=sent).json() == example
    assert api.post("/api/populations/build", files=sent, data={"keep": "false"}).json()["rows"] == 10_000

    shipped = api.get("/api/populations/fr-deciles-2017/inputs")
    assert shipped.status_code == 404 and "not made from tables" in _in_words(shipped)
    assert api.delete(f"/api/populations/{kept}").status_code == 204
    assert api.get(f"/api/populations/{kept}/inputs").status_code == 404


# --- What is refused ------------------------------------------------------------------------------------


def _table(name: str, text: str) -> Any:
    return lambda inputs: inputs["tables"].update({name: text})


def _described(**changes: Any) -> Any:
    return lambda inputs: inputs["description"].update(changes)


def _step(place: int, **changes: Any) -> Any:
    return lambda inputs: inputs["description"]["steps"][place].update(changes)


def _number(place: int, **changes: Any) -> Any:
    return lambda inputs: inputs["description"]["assumptions"][place].update(changes)


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (
            _table("persons.csv", "persons,count\n1,620\n2,-680\n3,500\n"),
            ("persons.csv", "line 3", "0 or more"),
        ),
        (_table("persons.csv", "persons,count\n1,620\nTotal,1800\n"), ("persons.csv", "line 3", "Remove")),
        (
            _table("tenure.csv", "persons,tenure,share\n1,owner,48\n1,tenant,42\n"),
            ("add up to 90", "lines 2 and 3"),
        ),
        (_table("tenure.csv", "person,tenure,share\n1,owner,48\n1,tenant,52\n"), ("Did you mean 'persons'",)),
        (lambda inputs: inputs["tables"].pop("cars.csv"), ("cars.csv", "no such file", "add the file")),
        (_table("persons.csv", ""), ("persons.csv",)),
        (_table("persons.csv", "persons;count\n1;620\n"), ("persons.csv", "commas")),
        (_described(steps=[]), ("no income",)),
        (_described(start={"households": "all_households", "rows": "many"}), ("start: rows", "whole number")),
        (_described(start={"households": "all_households", "rows": None}), ("a number of rows",)),
        (_number(0, value=-5, range="none"), ("'all_households' is not above 0",)),
        (_described(years=2024), ("years", "list of whole numbers")),
        (_described(sources=[]), ("No source gives persons.csv",)),
        (_step(0, tables="persons.csv"), ("add persons: tables", "between [ and ]")),
        (_step(0, colour="blue"), ("'colour' is not known", "add persons")),
        (_step(8, total="all_the_oil"), ("no source and no range", "assumptions")),
        (_number(1, value=0.5), ("outside its range: 0 to 0.4",)),
        (_number(1, value=2, range=[0, 3]), ("strengths of its links add up to 2", "from -1 to 1")),
        (_number(1, range=""), ("range",)),
    ],
    ids=[
        "a negative number",
        "a line of totals",
        "shares that miss some",
        "a word misspelt",
        "a file missing",
        "an empty file",
        "semicolons",
        "nothing to simulate",
        "rows in words",
        "no rows",
        "a negative number of households",
        "a year alone",
        "no source",
        "a table alone",
        "an unknown word",
        "a number without a source",
        "a value outside its range",
        "a link too strong",
        "no range",
    ],
)
def test_a_mistake_is_refused_with_its_place_and_how_to_correct_it(
    change: Any, expected: tuple[str, ...], api: TestClient, example: Inputs
) -> None:
    inputs = copy.deepcopy(example)
    change(inputs)
    answer = send_population(api, inputs)
    assert answer.status_code == 422, answer.json()
    words = _in_words(answer)
    assert not [one for one in expected if one not in words], words
    assert "reformlab-" not in json.dumps(answer.json())  # the folder of the server


@pytest.mark.parametrize("place", ["../recipe.json", "/etc/hostname", "..\\secret.csv", "inputs/persons.csv"])
def test_a_description_only_reads_the_tables_sent_with_it(
    place: str, api: TestClient, example: Inputs
) -> None:
    inputs = copy.deepcopy(example)
    inputs["description"]["sources"][0]["tables"].append(place)
    inputs["description"]["steps"][0]["tables"] = [place]
    answer = send_population(api, inputs)
    assert answer.status_code == 422 and "is the path of a file" in _in_words(answer)


def _sent(api: TestClient, *files: tuple[str, bytes | str]) -> Any:
    return api.post("/api/populations/read", files=[("files", (name, content)) for name, content in files])


def _zip(files: dict[str, bytes]) -> bytes:
    held = io.BytesIO()
    with zipfile.ZipFile(held, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return held.getvalue()


_BOMB = "a: &a [x, x, x, x, x, x, x, x, x]\n" + "".join(
    f"{two}: &{two} [{', '.join([f'*{one}'] * 9)}]\n" for one, two in zip("abcdefgh", "bcdefghi", strict=True)
)


@pytest.mark.parametrize(
    ("files", "expected"),
    [
        ([("a.csv", "x,count\n1,2\n")], "0 descriptions"),
        ([("a.yaml", "id: a"), ("b.yml", "id: b")], "2 descriptions"),
        ([("a.yaml", "id: a"), ("x/a.csv", "1"), ("a.csv", "2")], "Two files are called 'a.csv'"),
        ([("a.yaml", "id: a"), ("homes.parquet", b"PAR1")], "save it as CSV"),
        ([("a.yaml", "id: a"), ("run.py", "print(1)")], "neither a table nor a description"),
        ([("a.yaml", "id: [a")], "a.yaml cannot be read"),
        ([("a.yaml", "- a\n- b")], "no 'steps:'"),
        ([("a.yaml", _BOMB)], "alias"),
        ([("a.yaml", "[" * 20_000)], "a.yaml cannot be read"),
        ([("a.yaml", "value: .nan")], "a.yaml cannot be read"),
        ([("a.json", '{"value": NaN}')], "a.json cannot be read"),
        ([("a.json", "{'id': 1")], "a.json cannot be read"),
        ([("a.yaml", "a: [1, 2]\n" * 21_000)], "200 kB at most"),
        ([("a.json", json.dumps({"a": "b" * 200_000}))], "200 kB at most"),
        ([("a.yaml", "!!python/object/apply:os.system ['true']")], "a.yaml cannot be read"),
        ([("a.zip", b"PK nothing")], "'a.zip' cannot be opened"),
        ([("a.yaml", "id: a"), *((f"{one}.csv", "1") for one in range(100))], "100 files at most"),
        ([("a.yaml", "id: a"), ("a.csv", b"1" * 5_000_001)], "5 MB in all"),
        ([("a.zip", _zip({"a.yaml": b"id: a", "a.csv": b"0" * 200_000_000}))], "5 MB in all"),
    ],
    ids=[
        "no description",
        "two descriptions",
        "two files of one name",
        "Parquet",
        "a program",
        "broken YAML",
        "a list",
        "billions of values",
        "too deep",
        "not a number",
        "not a number in JSON",
        "broken JSON",
        "a large description",
        "a large description in JSON",
        "a command",
        "a broken ZIP",
        "many files",
        "a large file",
        "a small ZIP with a large file",
    ],
)
def test_files_that_are_no_description_with_its_tables_are_refused(
    files: list[tuple[str, bytes | str]], expected: str, api: TestClient
) -> None:
    started = time.monotonic()
    answer = _sent(api, *files)
    assert answer.status_code in (413, 422), answer.json()
    assert expected in _in_words(answer)
    assert time.monotonic() - started < 5


def test_the_folders_of_a_zip_and_what_a_computer_adds_do_not_count(api: TestClient) -> None:
    files = {"my region/a.yaml": b"id: a", "../../b.csv": b"b", "__MACOSX/my region/._a.yaml": b"\x00"}
    assert _sent(api, ("a.zip", _zip(files))).json() == {"description": {"id": "a"}, "tables": {"b.csv": "b"}}


def test_a_table_saved_by_a_french_excel_keeps_its_accents(api: TestClient) -> None:
    text = "statut,count\nPropriétaire,1\n"
    for encoding in ("cp1252", "utf-8-sig", "utf-16"):
        read = _sent(api, ("a.yaml", "id: a"), ("a.csv", text.encode(encoding))).json()
        assert read["tables"] == {"a.csv": text}


def test_a_population_too_large_for_the_server_is_refused_before_it_is_made(
    api: TestClient, example: Inputs
) -> None:
    start = {"households": "all_households", "rows": 100_001}
    answer = send_population(api, _with(example, start=start))
    assert answer.status_code == 422 and "makes 100,000 at most" in _in_words(answer)


# --- The process that makes it --------------------------------------------------------------------------


def test_the_process_that_makes_it_receives_no_setting_of_the_server(
    api: TestClient, example: Inputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("A_SECRET_OF_THE_SERVER", "hidden")
    seen: list[dict[str, str]] = []
    work = threading.Thread(target=send_population, args=(api, _with(example)))
    work.start()
    while work.is_alive() and not seen:
        for child in psutil.Process().children():
            try:
                if "reformlab.population.pipeline" in child.cmdline():
                    seen.append(child.environ())
            except psutil.Error:
                continue
    work.join()
    assert seen and all(set(one) <= {"OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "LC_CTYPE"} for one in seen)
    assert all(one["OPENBLAS_NUM_THREADS"] == "1" for one in seen)  # a dozen threads would slow the others


def test_a_population_too_long_to_make_is_stopped(
    api: TestClient, example: Inputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(making, "MOST_SECONDS", 0.05)
    answer = send_population(api, example)
    assert answer.status_code == 422 and "takes too long" in _in_words(answer)
    running = [child for child in psutil.Process().children() if child.status() != psutil.STATUS_ZOMBIE]
    assert not [child for child in running if "reformlab.population.pipeline" in child.cmdline()]


def test_a_population_that_needs_too_much_memory_is_refused(api: TestClient, example: Inputs) -> None:
    """Each household is alone in its group, and each group has a word of its own: 100 million shares."""
    inputs = copy.deepcopy(example)
    words = "".join(f"{one},w{one},100\n" for one in range(1, 10_001))
    inputs["tables"] = {
        "income.csv": example["tables"]["income.csv"],
        "words.csv": f"each,word,share\n{words}",
    }
    inputs["description"]["sources"][0]["tables"] = [*inputs["tables"]]
    inputs["description"]["steps"] = [
        {"add": "income", "tables": ["income.csv"], "shape": "logistic"},
        {"rank": "each", "of": "income", "into": 10_000},
        {"add": "word", "tables": ["words.csv"]},
    ]
    answer = send_population(api, inputs)
    assert answer.status_code == 422 and "needs too much memory" in _in_words(answer)


def test_only_one_population_is_made_at_a_time(
    api: TestClient, example: Inputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(making, "MOST_WAITING", 0.1)
    with making._one_at_a_time:
        answer = send_population(api, example)
    assert answer.status_code == 503 and "Try again in a few seconds" in _in_words(answer)
    assert send_population(api, example).status_code == 200
