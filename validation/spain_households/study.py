# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Spanish households made from small tables, compared with the survey behind the tables.

The household budget survey 2019 of INE, Encuesta de Presupuestos Familiares, is free to download without an
account. So the truth is known: 20,000 real households. This script reads the survey, writes the tables that a
statistics office could publish, makes households from the tables alone with
``reformlab.population.pipeline``, and compares what no table showed.

The tables, their description and what is kept to compare are in ``tests/fixtures/spain-2019/``: the tests
make the same households without the survey.

    uv run python validation/spain_households/study.py    # downloads 170 MB the first time
"""

from __future__ import annotations

import io
import sys
import zipfile
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pa_csv
import pyarrow.parquet as pq

from reformlab.data.weights import weighted_deciles, weighted_quantile
from reformlab.population.download import download
from reformlab.population.pipeline import build, read_description

HERE = Path(__file__).resolve().parent
FOLDER = HERE.parents[1] / "tests" / "fixtures" / "spain-2019"
URL = "https://www.ine.es/ftp/microdatos/epf2006/datos_2019.zip"
DATA = Path.home() / ".reformlab" / "validation" / "ine_epf_2019.zip"
GAS, PETROL, DIESEL = "0452", "07222", "07221"  # codes of the spending on energy, in the design of the files
Columns = dict[str, np.ndarray]


def _table(archive: zipfile.ZipFile, name: str, columns: list[str]) -> pa.Table:
    """Read one of the files of the survey, a ZIP inside the ZIP."""
    with zipfile.ZipFile(io.BytesIO(archive.read(f"EPF{name}_2019.zip"))) as inner:
        (path,) = [path for path in inner.namelist() if path.endswith(f"md_EPF_{name}_2019.parquet")]
        return pq.read_table(io.BytesIO(inner.read(path)), columns=columns)


def _numbers(column: pa.ChunkedArray, divisor: float = 1) -> np.ndarray:
    empty = pc.equal(pc.utf8_trim_whitespace(column), "")
    return np.asarray(pc.fill_null(pc.if_else(empty, "0", column), "0").cast(pa.float64())) / divisor


def _words(column: pa.ChunkedArray, words: dict[str, str], others: str) -> np.ndarray:
    return np.array([words.get(code or "", others) for code in column.to_pylist()])


def survey(data: Path = DATA) -> Columns:
    """Return the households of the survey, with the columns that the tables use."""
    with zipfile.ZipFile(data) as archive:
        homes = _table(
            archive,
            "hogar",
            ["NUMERO", "CCAA", "TAMAMU", "FACTOR", "NMIEMB", "UC2", "REGTEN", "TIPOEDIF", "CALEF", "FUENCALE"]
            + ["IMPEXAC"],
        )
        bought = _table(archive, "gastos", ["NUMERO", "CODIGO", "GASTO"])
    weight, units = _numbers(homes["FACTOR"], 1e6), _numbers(homes["UC2"], 10)
    income = 12 * _numbers(homes["IMPEXAC"])
    living = np.maximum(income / units, 1)  # a few households declare no income
    is_heated = homes["CALEF"].to_numpy(zero_copy_only=False) == "1"
    heating = _words(
        homes["FUENCALE"],
        {"1": "electricity", "2": "gas", "3": "oil or bottled gas", "4": "oil or bottled gas"},
        "wood or other",
    )
    row = {home: i for i, home in enumerate(homes["NUMERO"].to_pylist())}

    def spending(code: str) -> np.ndarray:
        """Return what each household spends on an energy, in EUR a year."""
        lines = bought.filter(pc.starts_with(bought["CODIGO"], code))
        at = np.array([row[home] for home in lines["NUMERO"].to_pylist()])
        return np.bincount(at, _numbers(lines["GASTO"], 100), len(weight)) / weight

    petrol, diesel = spending(PETROL), spending(DIESEL)
    motor = np.select(
        [(petrol > 0) & (diesel > 0), petrol > 0, diesel > 0], ["both", "petrol", "diesel"], "none"
    )
    return {
        "weight": weight,
        "people": _numbers(homes["NMIEMB"]),
        "consumption_units": units,
        "living": living,
        "motor_spending": petrol + diesel,
        "gas": spending(GAS),
        "community": homes["CCAA"].to_numpy(zero_copy_only=False).astype(str),
        "town": _words(
            homes["TAMAMU"],
            {"1": "100,000 or more", "2": "20,000 to 99,999", "3": "20,000 to 99,999"},
            "under 20,000",
        ),
        "persons": np.minimum(_numbers(homes["NMIEMB"]), 5).astype(int),
        "tenure": _words(
            homes["REGTEN"], {"1": "owner", "2": "owner", "3": "tenant", "4": "tenant"}, "free of charge"
        ),
        "dwelling": _words(homes["TIPOEDIF"], {"1": "house", "2": "house"}, "flat"),
        "heating": np.where(is_heated, heating, "none"),
        "motor": motor,
        "income_decile": weighted_deciles(living, weight),
    }


# --- The tables ---------------------------------------------------------------------------------------


def _groups(homes: Columns, keys: list[str]) -> pa.Table:
    return pa.table({key: homes[key] for key in keys})


def counts(homes: Columns, *keys: str) -> pa.Table:
    """Count the households of each case."""
    table = _groups(homes, list(keys)).append_column("count", pa.array(homes["weight"]))
    table = table.group_by(list(keys), use_threads=False).aggregate([("count", "sum")])
    table = table.sort_by([(key, "ascending") for key in keys])
    return table.set_column(
        table.column_names.index("count_sum"), "count", pc.round(table["count_sum"]).cast(pa.int64())
    ).select([*keys, "count"])


def means(homes: Columns, amount: str, key: str) -> pa.Table:
    """Return the mean amount of each group."""
    values = np.unique(homes[key])
    mean = [
        np.average(homes[amount][rows], weights=homes["weight"][rows])
        for rows in homes[key] == values[:, None]
    ]
    return pa.table({key: values, "mean": np.round(mean, 4)})


def deciles(homes: Columns, amount: str, key: str = "", counted: str = "") -> pa.Table:
    """Return the deciles of an amount, for each group: ten intervals with a tenth each."""
    weight = homes["weight"] * (homes[counted] if counted else 1)
    lines: dict[str, list] = {key: [], "from": [], "to": [], "share": []}
    for value in np.unique(homes[key]) if key else [""]:
        rows = homes[key] == value if key else np.ones(len(weight), dtype=bool)
        limits = [weighted_quantile(homes[amount][rows], weight[rows], tenth / 10) for tenth in range(1, 10)]
        limits = [round(limit) for limit in limits]
        lines[key] += [value] * 10
        lines["from"] += [None, *limits]
        lines["to"] += [*limits, None]
        lines["share"] += [0.1] * 10
    return pa.table({name: values for name, values in lines.items() if name})


def write_tables(homes: Columns, folder: Path = FOLDER) -> None:
    """Write the tables given to the pipeline, and in another folder those kept to compare."""
    drivers = {name: values[homes["motor"] != "none"] for name, values in homes.items()}
    homes = homes | {"income": homes["living"] * homes["consumption_units"]}
    given = {
        "community": counts(homes, "community"),
        "community_town": counts(homes, "community", "town"),
        "persons": counts(homes, "persons"),
        "units_by_persons": means(homes, "consumption_units", "persons"),
        "people_by_persons": means(homes, "people", "persons"),
        "community_tenure": counts(homes, "community", "tenure"),
        "persons_tenure": counts(homes, "persons", "tenure"),
        "living_all": deciles(homes, "living", counted="people"),
        "living_persons": deciles(homes, "living", "persons", counted="people"),
        "living_tenure": deciles(homes, "living", "tenure", counted="people"),
        "town_dwelling": counts(homes, "town", "dwelling"),
        "tenure_dwelling": counts(homes, "tenure", "dwelling"),
        "community_heating": counts(homes, "community", "heating"),
        "dwelling_heating": counts(homes, "dwelling", "heating"),
        "persons_motor": counts(homes, "persons", "motor"),
        "town_motor": counts(homes, "town", "motor"),
        "tenth_motor": counts(homes, "income_decile", "motor"),
        "motor_all": deciles(drivers, "motor_spending"),
        "motor_tenth": deciles(drivers, "motor_spending", "income_decile"),
        "gas_by_heating": means(homes, "gas", "heating"),
    }
    never_given = {
        "tenth_heating": counts(homes, "income_decile", "heating"),
        "tenure_heating": counts(homes, "tenure", "heating"),
        "gas_by_tenth": means(homes, "gas", "income_decile"),
        "motor_spending_by_persons": means(homes, "motor_spending", "persons"),
        "income_by_persons": means(homes, "income", "persons"),
    }
    quotes = pa_csv.WriteOptions(quoting_style="needed")
    for part, tables in ((folder, given), (folder / "never_given", never_given)):
        part.mkdir(parents=True, exist_ok=True)
        for name, table in tables.items():
            pa_csv.write_csv(table, part / f"{name}.csv", quotes)


# --- The comparison -------------------------------------------------------------------------------------


def misplaced(one: pa.Table, other: pa.Table) -> float:
    """Return the % of households to move from one case to another so that two tables of counts agree."""
    keys = one.column_names[:-1]
    shares = []
    for table in (one, other):
        rows = zip(*(map(str, table[key].to_pylist()) for key in keys), strict=True)
        count = np.asarray(table["count"], dtype=float)
        shares.append(dict(zip(rows, count / count.sum(), strict=True)))
    cases = shares[0].keys() | shares[1].keys()
    return 50 * sum(abs(shares[0].get(case, 0) - shares[1].get(case, 0)) for case in cases)


def figures(folder: Path = FOLDER) -> list[tuple[str, float, float, int, str]]:
    """Make the households from the tables, and return each figure that no table gave.

    Each one has its name, the value of the survey, ours, the number of decimals, and where it comes from.
    """
    description = read_description(folder / "description.yaml")
    known = {file.stem: pa_csv.read_csv(file) for file in sorted((folder / "never_given").glob("*.csv"))}

    def homes(**change: float) -> Columns:
        table = build(description, change).table
        columns = {name: table[name].to_numpy(zero_copy_only=False) for name in table.column_names}
        return columns | {"weight": columns["household_weight"]}

    ours = homes()
    linked = [
        (
            f"Households misplaced by tenth and heating, strength {strength / 10}, %",
            misplaced(
                counts(homes(income_and_heating=strength / 10), "income_decile", "heating"),
                known["tenth_heating"],
            ),
        )
        for strength in (0, 2, 3, 4, 5, 6, 10)
    ]
    linked.append(
        (
            "Households misplaced by tenure and heating, %",
            misplaced(counts(ours, "tenure", "heating"), known["tenure_heating"]),
        )
    )
    result = [(label, 0.0, value, 1, "0 if the survey was found again") for label, value in linked]
    for name, amount, key, words in (
        ("gas_by_tenth", "gas", "income_decile", "Gas, EUR a year, tenth"),
        ("motor_spending_by_persons", "motor_spending", "persons", "Motor fuel, EUR a year, persons:"),
        ("income_by_persons", "income", "persons", "Income, EUR a year, persons:"),
    ):
        for true, found in zip(known[name].to_pylist(), means(ours, amount, key).to_pylist(), strict=True):
            result.append((f"{words} {true[key]}", true["mean"], found["mean"], 0, "survey"))
    return result


def halves(homes: Columns) -> float:
    """Return the % misplaced by tenth and heating between two halves of the survey: what chance does."""
    tables = []
    for start in (0, 1):
        half = {name: values[start::2] for name, values in homes.items()}
        half["income_decile"] = weighted_deciles(half["living"], half["weight"])
        tables.append(counts(half, "income_decile", "heating"))
    return misplaced(*tables)


if __name__ == "__main__":
    sys.path.insert(0, str(HERE.parent))
    from report import Figure, write

    download(URL, DATA)
    homes = survey()
    write_tables(homes)
    write(
        HERE / "result.md",
        "Households of Spain made from tables, against the survey the tables come from",
        DATA,
        "ReformLab, `population.pipeline`, from `tests/fixtures/spain-2019/`",
        [
            *(Figure(*figure) for figure in figures()),
            Figure(
                "The same by tenth and heating, between two halves of the survey, %",
                0,
                halves(homes),
                1,
                "chance",
            ),
        ],
    )
