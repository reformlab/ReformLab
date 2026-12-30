# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Tax on diesel raised to the level of petrol in Spain: who loses, by tenth of households.

Published: Tomás et al. (2023), Energy Policy 177, 113558, https://doi.org/10.1016/j.enpol.2023.113558,
free text at https://zaguan.unizar.es/record/126440. Data: household budget survey 2019 of INE,
Encuesta de Presupuestos Familiares, free to download without an account.

This script does the computation alone. ReformLab does not read this survey yet: lot 7.

    uv run python validation/spain_diesel/study.py    # downloads 86 MB the first time
"""

from __future__ import annotations

import io
import sys
import urllib.request
import zipfile
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
URL = "https://www.ine.es/ftp/microdatos/epf2006/datos_2019.zip"
DATA = Path.home() / ".reformlab" / "validation" / "ine_epf_2019.zip"
DIESEL = "07221"
OUTSIDE = ["05", "18", "19"]  # Canary Islands, Ceuta and Melilla: this tax does not apply there
PRICE_RISE, ELASTICITY = 0.087, -0.201
# Figure 4 of the study, scenario Ref-Diesel, tenths 1 to 10: loss in % of spending. Read on the
# picture at 400 dots per inch, so within about 0.01.
PUBLISHED_LOSSES = (0.135, 0.175, 0.180, 0.189, 0.166, 0.184, 0.176, 0.166, 0.153, 0.121)


def _table(archive: zipfile.ZipFile, name: str, columns: list[str]) -> pa.Table:
    """Read one of the files of the survey, a ZIP inside the ZIP."""
    with zipfile.ZipFile(io.BytesIO(archive.read(f"EPF{name}_2019.zip"))) as inner:
        (path,) = [path for path in inner.namelist() if path.endswith(f"md_EPF_{name}_2019.parquet")]
        return pq.read_table(io.BytesIO(inner.read(path)), columns=columns)


def _numbers(column: pa.ChunkedArray, divisor: float = 1) -> np.ndarray:
    return np.asarray(pc.fill_null(column, "0").cast(pa.float64())) / divisor


def gini(values: np.ndarray, weights: np.ndarray) -> float:
    """Return the Gini index of a weighted distribution."""
    order = np.argsort(values, kind="stable")
    people = np.append(0, np.cumsum(weights[order])) / weights.sum()
    money = np.append(0, np.cumsum((values * weights)[order])) / (values * weights).sum()
    return float(1 - np.sum(np.diff(people) * (money[1:] + money[:-1])))


def figures(data: Path = DATA) -> list[tuple[str, float, float, int, str]]:
    """Return each figure: its name, the published value, ours, the decimals, and its origin."""
    with zipfile.ZipFile(data) as archive:
        homes = _table(archive, "hogar", ["NUMERO", "CCAA", "FACTOR", "UC2", "GASTOT"])
        bought = _table(archive, "gastos", ["NUMERO", "CODIGO", "GASTO"])
    homes = homes.filter(pc.invert(pc.is_in(homes["CCAA"], pa.array(OUTSIDE))))
    bought = bought.filter(pc.equal(bought["CODIGO"], DIESEL))
    # Amounts in the files are cents, already multiplied by the number of households (FACTOR).
    weights, spending = _numbers(homes["FACTOR"], 1e6), _numbers(homes["GASTOT"], 100)
    row = {home: i for i, home in enumerate(homes["NUMERO"].to_pylist())}
    diesel = np.zeros(len(row))
    for home, amount in zip(bought["NUMERO"].to_pylist(), _numbers(bought["GASTO"], 100), strict=True):
        if home in row:
            diesel[row[home]] += amount

    order = np.argsort(spending / weights / _numbers(homes["UC2"], 10), kind="stable")
    middle = (np.cumsum(weights[order]) - weights[order] / 2) / weights.sum()
    tenth = np.empty(len(order), dtype=int)
    tenth[order] = np.minimum((middle * 10).astype(int), 9)
    loss = diesel * ((1 + PRICE_RISE) * (1 + ELASTICITY * PRICE_RISE) - 1)
    aid = np.where(tenth < 4, 166.0, 0.0) * weights

    in_table_4, on_figure_4 = "table 4", "figure 4, read on the picture"
    return [
        ("Gini index of spending, today", 0.313, gini(spending / weights, weights), 3, in_table_4),
        (
            "Gini index with 166 EUR for tenths 1 to 4",
            0.311,
            gini((spending - loss + aid) / weights, weights),
            3,
            in_table_4,
        ),
        *(
            (
                f"Loss of tenth {i + 1}, % of spending",
                published,
                float(100 * loss[tenth == i].sum() / spending[tenth == i].sum()),
                3,
                on_figure_4,
            )
            for i, published in enumerate(PUBLISHED_LOSSES)
        ),
    ]


if __name__ == "__main__":
    sys.path.insert(0, str(HERE.parent))
    from report import Figure, write

    if not DATA.exists():
        DATA.parent.mkdir(parents=True, exist_ok=True)
        partial = DATA.with_suffix(".part")
        urllib.request.urlretrieve(URL, partial)
        partial.rename(DATA)
    write(
        HERE / "result.md",
        "Tax on diesel in Spain: ours against the published figures",
        DATA,
        "this script alone, not by ReformLab yet",
        [Figure(*figure) for figure in figures()],
    )
