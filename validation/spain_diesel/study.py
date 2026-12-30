# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Tax on diesel raised to the level of petrol in Spain: who loses, by tenth of households.

Published: Tomás et al. (2023), Energy Policy 177, 113558, https://doi.org/10.1016/j.enpol.2023.113558,
free text at https://zaguan.unizar.es/record/126440. Data: household budget survey 2019 of INE,
Encuesta de Presupuestos Familiares, free to download without an account.

The survey becomes a table that ReformLab reads like the one of any user. ReformLab sorts the
households, computes the tax and pays it back. What the study counts in its own way is computed
from these results: see ``figures``.

    uv run python validation/spain_diesel/study.py    # downloads 170 MB the first time
"""

from __future__ import annotations

import io
import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from reformlab.data.emission_factors import KG_CO2_PER_UNIT
from reformlab.data.weights import household_tenths
from reformlab.interfaces.api import ScenarioConfig, load_population, run_scenario
from reformlab.population.download import download
from reformlab.templates.carbon_tax.sensitivity import PriceResponse, Variant, carbon_tax_sensitivity
from reformlab.templates.schema import CarbonTaxParameters

HERE = Path(__file__).resolve().parent
URL = "https://www.ine.es/ftp/microdatos/epf2006/datos_2019.zip"
DATA = Path.home() / ".reformlab" / "validation" / "ine_epf_2019.zip"
YEAR = 2019
DIESEL, LITRES = "07221", "energy_transport_diesel"
OUTSIDE = ["05", "18", "19"]  # Canary Islands, Ceuta and Melilla: this tax does not apply there
PRICE_RISE, ELASTICITY = 0.087, -0.201  # section 3.1 of the study, short term
# Table S.1 of the supplement, scenario Ref-Diesel, tenths 1 to 10: loss in EUR a home, and in % of spending.
# https://ars.els-cdn.com/content/image/1-s2.0-S030142152300143X-mmc1.docx
LOSSES_EUR = (16, 29, 35, 42, 43, 53, 58, 62, 68, 74)
LOSSES_PCT = (0.14, 0.17, 0.18, 0.19, 0.17, 0.18, 0.18, 0.16, 0.15, 0.12)


def _table(archive: zipfile.ZipFile, name: str, columns: list[str]) -> pa.Table:
    """Read one of the files of the survey, a ZIP inside the ZIP."""
    with zipfile.ZipFile(io.BytesIO(archive.read(f"EPF{name}_2019.zip"))) as inner:
        (path,) = [path for path in inner.namelist() if path.endswith(f"md_EPF_{name}_2019.parquet")]
        return pq.read_table(io.BytesIO(inner.read(path)), columns=columns)


def _numbers(column: pa.ChunkedArray, divisor: float) -> np.ndarray:
    return np.asarray(pc.fill_null(column, "0").cast(pa.float64())) / divisor


def households(data: Path = DATA) -> tuple[pa.Table, float]:
    """Return the survey as a table for ReformLab, and the mean price of a litre of diesel.

    ``income`` is what the household spends in the year, because the study sorts and compares
    households by their spending. 142 homes bought diesel but have no litres in the survey: they
    get their spending divided by the mean price.
    """
    with zipfile.ZipFile(data) as archive:
        homes = _table(archive, "hogar", ["NUMERO", "CCAA", "FACTOR", "UC2", "GASTOT"])
        bought = _table(archive, "gastos", ["NUMERO", "CODIGO", "GASTO", "CANTIDAD"])
    homes = homes.filter(pc.invert(pc.is_in(homes["CCAA"], pa.array(OUTSIDE))))
    bought = bought.filter(pc.equal(bought["CODIGO"], DIESEL))
    bought = bought.filter(pc.is_in(bought["NUMERO"], homes["NUMERO"].combine_chunks()))
    # The files give cents and hundredths of a litre, multiplied by the households of the row (FACTOR)
    spent, litres = _numbers(bought["GASTO"], 100), _numbers(bought["CANTIDAD"], 100)
    price = float(spent[litres > 0].sum() / litres.sum())
    of_home = dict(
        zip(bought["NUMERO"].to_pylist(), np.where(litres > 0, litres, spent / price), strict=True)
    )
    weights = _numbers(homes["FACTOR"], 1e6)
    diesel = np.array([of_home.get(home, 0.0) for home in homes["NUMERO"].to_pylist()])
    return (
        pa.table(
            {
                "household_id": homes["NUMERO"],
                "household_weight": weights,
                "income": _numbers(homes["GASTOT"], 100) / weights,
                "consumption_units": _numbers(homes["UC2"], 10),
                LITRES: diesel / weights,
            }
        ),
        price,
    )


def gini(values: np.ndarray, weights: np.ndarray) -> float:
    """Return the Gini index of a weighted distribution."""
    order = np.argsort(values, kind="stable")
    people = np.append(0, np.cumsum(weights[order])) / weights.sum()
    money = np.append(0, np.cumsum((values * weights)[order])) / (values * weights).sum()
    return float(1 - np.sum(np.diff(people) * (money[1:] + money[:-1])))


def figures(data: Path = DATA) -> list[tuple[str, float, float, int, str]]:
    """Return each figure: its name, the published value, ours, the decimals, and its origin."""
    table, price = households(data)
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "spain.parquet"
        pq.write_table(table, file)
        population = load_population(file)
    read = population.tables["default"]
    weights, spending = (np.asarray(read[name]) for name in ("household_weight", "income"))
    tenths = household_tenths(read)

    # The rise of the price, written as a carbon tax. It weighs on diesel alone because the table
    # has no other fuel. The emission factor cancels out, so this study does not check it.
    policy = {
        "rate_schedule": {YEAR: PRICE_RISE * price / (KG_CO2_PER_UNIT["transport_diesel"] / 1000)},
        "covered_categories": ["transport_fuel"],
    }

    def spending_after(last_tenth: int) -> tuple[np.ndarray, float]:
        """Return the spending of each home once the tax is paid back up to this tenth, and the aid.

        Households do not react to the price here, so the tax and the aid are 2 % higher.
        """
        aid = {
            "redistribution_type": "progressive_dividend",
            "income_weights": {f"decile_{i}": float(i <= last_tenth) for i in range(1, 11)},
        }
        reform = policy | aid if last_tenth else policy
        scenario = ScenarioConfig("diesel-spain", reform, YEAR, YEAR, policy_type="carbon_tax")
        panel = run_scenario(scenario, population=population).panel_output.table
        return np.asarray(panel["disposable_income"]), float(pc.max(panel["redistribution"]).as_py())

    less_diesel = Variant(
        "study",
        "Households buy less diesel when its price rises",
        "Tomás et al. 2023, section 3.1",
        price_response={LITRES: PriceResponse(ELASTICITY, price)},
    )
    same_litres, fewer_litres = carbon_tax_sensitivity(
        read, [CarbonTaxParameters(**policy)], YEAR, [less_diesel]
    )
    after_tax, _ = spending_after(0)
    after_4, aid_4 = spending_after(4)
    after_7, aid_7 = spending_after(7)

    def palma(values: np.ndarray) -> float:
        """Return the share of the last tenth over the share of the first four."""
        total = values * weights
        return float(total[tenths == 10].sum() / total[tenths <= 4].sum())

    def loss(tenth: int) -> tuple[float, float]:
        """Return the rise of spending on diesel, in EUR a home and in % of all spending.

        It is the tax paid, less the litres no longer bought.
        """
        paid, without_response = (
            result.mean_tax_by_decile[tenth - 1] for result in (fewer_litres, same_litres)
        )
        saved = (without_response - paid) / PRICE_RISE
        mean = np.average(spending[tenths == tenth], weights=weights[tenths == tenth])
        return paid - saved, float(100 * (paid - saved) / mean)

    losses = [loss(tenth) for tenth in range(1, 11)]
    text, table_4, supplement = "section 3.1", "table 4", "supplement, table S.1"
    return [
        ("Tax paid by households, bn EUR", 1.242, fewer_litres.revenue / 1e9, 3, text),
        ("Aid to tenths 1 to 4, EUR a home", 166, aid_4, 0, "table 3"),
        ("Aid to tenths 1 to 7, EUR a home", 95, aid_7, 0, "table 3"),
        ("Gini index of spending, today", 0.313, gini(spending, weights), 3, table_4),
        ("Gini index, tax not paid back", 0.313, gini(after_tax, weights), 3, table_4),
        ("Gini index, tax paid back to tenths 1 to 4", 0.311, gini(after_4, weights), 3, table_4),
        ("Gini index, tax paid back to tenths 1 to 7", 0.312, gini(after_7, weights), 3, table_4),
        ("Palma index of spending, today", 0.886, palma(spending), 3, table_4),
        ("Palma index, tax not paid back", 0.886, palma(after_tax), 3, table_4),
        ("Palma index, tax paid back to tenths 1 to 4", 0.876, palma(after_4), 3, table_4),
        ("Palma index, tax paid back to tenths 1 to 7", 0.880, palma(after_7), 3, table_4),
        *(
            (f"Loss of tenth {tenth}, EUR a home", published, ours, 0, supplement)
            for tenth, published, (ours, _) in zip(range(1, 11), LOSSES_EUR, losses, strict=True)
        ),
        *(
            (f"Loss of tenth {tenth}, % of spending", published, ours, 2, supplement)
            for tenth, published, (_, ours) in zip(range(1, 11), LOSSES_PCT, losses, strict=True)
        ),
    ]


if __name__ == "__main__":
    sys.path.insert(0, str(HERE.parent))
    from report import Figure, write

    download(URL, DATA)
    write(
        HERE / "result.md",
        "Tax on diesel in Spain: ours against the published figures",
        DATA,
        "ReformLab, `load_population`, `run_scenario` and `carbon_tax_sensitivity`",
        [Figure(*figure) for figure in figures()],
    )
