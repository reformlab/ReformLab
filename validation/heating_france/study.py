# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Choice of a heating system in French houses on gas: two checks on choices that the model did not see.

- **Over time.** The constants are read on the choices of 2019. The prices, the aid and the energy prices of
  2022-2023 then have to give the choices of 2022-2023.
- **By income.** One constant for all owners, read on those of 2019: do the prices, the aid and the bills
  give the heat pumps of each income?

Observed in 2019: SDES, survey Tremi 2020, public file, tabulated by ``observed``. In 2022-2023: SDES, survey
Trelo 2023, figure 3. The decision of each period holds its prices and aid, with their sources. The one of
2019 only holds what differs: homes, classes of income and reactions are those of 2022-2023.
The tolerances, 4 points over time and 3 points by income, were set before any calculation.

    uv run python examples/populations/fr_households_2019.py FOLDER FILES
    uv run python validation/heating_france/homes.py FOLDER
    uv run python validation/heating_france/study.py    # downloads 40 MB the first time
"""

from __future__ import annotations

import json
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pa_csv

from reformlab.investment import Decision, read_decision, with_variant
from reformlab.investment.model import Model, Year
from reformlab.investment.model import Path as Years
from reformlab.investment.run import columns_read
from reformlab.investment.situations import Situations
from reformlab.population.download import download

HERE = Path(__file__).resolve().parent
URL = "https://www.statistiques.developpement-durable.gouv.fr/media/4899/download?inline"
SURVEY = Path.home() / ".reformlab" / "validation" / "sdes_tremi_2020.csv"
HOMES = SURVEY.parent / "heating-france-homes" / "data.csv"  # written by homes.py, not in the repository
IN_2023 = HERE.parents[1] / "examples/populations/fr-households-2019/decisions/heating.json"

OPTIONS = ("gas", "heat pump", "wood", "electric")
IN_2022_2023 = np.array([18.8, 4.8, 1.6, 0.5])  # % of all systems replaced
# The classes of income of the survey, in euros a year
INCOMES = {
    "below 18,000 EUR": (0, 18_000),
    "from 18,000 to 38,000 EUR": (18_000, 38_000),
    "above 38,000 EUR": (38_000, np.inf),
}
IN_2019 = {  # % of the gas systems replaced: what ``observed`` finds in the survey
    "all": np.array([84.39, 7.62, 6.03, 1.96]),
    "owners": np.array([82.17, 8.74, 7.11, 1.99]),
    "below 18,000 EUR": np.array([80.44, 10.79, 5.46, 3.32]),
    "from 18,000 to 38,000 EUR": np.array([81.27, 8.03, 8.35, 2.35]),
    "above 38,000 EUR": np.array([83.71, 8.46, 6.75, 1.08]),
}


def observed(survey: Path) -> dict[str, np.ndarray]:
    """Tabulate the survey: the share of each option among the gas systems replaced in 2019 in houses."""
    parsed = pa_csv.ParseOptions(delimiter=";")
    empty = pa_csv.ConvertOptions(
        decimal_point=",", null_values=["", "_NC_", "_NR_"], strings_can_be_null=True
    )
    everyone = pa_csv.read_csv(survey, parse_options=parsed, convert_options=empty)
    works = [name for name in everyone.column_names if name.startswith("Q1_")]

    def answers(question: str) -> np.ndarray:
        return np.asarray(pc.fill_null(everyone[question].cast(pa.float64()), -1).to_numpy())

    replaced = np.any([answers(work) == 51 for work in works], axis=0)
    rows = replaced & (answers("Q31bis") == 11) & (answers("Q6_51") == 3)  # gas before, finished in 2019
    detail, energy = answers("Q14bis"), answers("Q14")
    taken = np.select(
        [
            np.isin(detail, [11, 12]),
            energy == 2,
            (energy == 4) | (detail == 16),
            (energy == 3) | (detail == 15),
        ],
        OPTIONS,
        "",
    )
    weight, owner = answers("wCal"), np.isin(answers("Q100"), [3, 4])
    groups = {"all": np.ones(len(rows), dtype=bool), "owners": owner}
    groups |= {income: owner & (answers("trev") == i) for i, income in enumerate(INCOMES, start=1)}
    found = {}
    for name, group in groups.items():
        amounts = np.array([weight[rows & group & (taken == option)].sum() for option in OPTIONS])
        found[name] = np.round(100 * amounts / amounts.sum(), 2)
    return found


def written() -> tuple[dict[str, Any], dict[str, Any]]:
    """Return the decision of 2019, then the one of 2022-2023."""
    then, now = (
        json.loads(path.read_text(encoding="utf-8")) for path in (HERE / "heating_2019.json", IN_2023)
    )
    same = then.pop("values_of_2022_2023")
    then["values"] += [value for value in now["values"] if value["name"] in same]
    return {name: now[name] for name in ("who", "classes", "words")} | then, now


def decision_of(data: Mapping[str, Any], shares: np.ndarray | None = None) -> Decision:
    """Read a decision without its barriers, and with these shares if they are given."""
    given = dict.fromkeys(("landlords", "aid_unknown"), 0.0)
    if shares is not None:
        chosen = ("heat_pump_chosen", "wood_chosen", "electric_chosen")
        given |= dict(zip(chosen, shares[1:].tolist(), strict=True))
    return with_variant(read_decision(data), {"set": given})


def predicted(known: Decision, asked: Decision, homes: pa.Table) -> np.ndarray:
    """Return the chance of each option, in %, when ``asked`` meets the constants of ``known``."""
    model = Model((known,), columns_read(homes, [known]), homes["household_weight"].to_numpy())
    rows = Situations.of(columns_read(homes, [asked]), homes["household_weight"].to_numpy())
    return 100 * model.chances(asked, asked.ways[0], rows, Year(2023, rows, Years()))


def figures(seen: Mapping[str, np.ndarray] = IN_2019) -> list[tuple[str, float, float, int]]:
    """Return each figure: its name, the observed value, ours, and the decimals written."""
    text = pa_csv.ConvertOptions(column_types={"department": pa.string()})
    homes = pa_csv.read_csv(HOMES, convert_options=text)
    homes = homes.filter(pc.and_(pc.equal(homes["dwelling"], "house"), pc.equal(homes["heating"], "gas")))
    weight = homes["household_weight"].to_numpy()

    then, now = written()
    later = predicted(decision_of(then, seen["all"]), decision_of(now), homes)
    later = np.average(later, axis=0, weights=weight)
    result = [
        (f"2022-2023, {option}, % of choices", 100 * share, ours, 1)
        for option, share, ours in zip(OPTIONS, IN_2022_2023 / IN_2022_2023.sum(), later, strict=True)
    ]

    owners = homes.filter(pc.equal(homes["tenure"], "owner"))
    decision = decision_of(then, seen["owners"])
    pumps, income = predicted(decision, decision, owners)[:, 1], owners["income"].to_numpy()
    for name, (low, high) in INCOMES.items():
        these = (income >= low) & (income < high)
        ours = np.average(pumps[these], weights=owners["household_weight"].to_numpy()[these])
        result.append((f"2019, heat pump, owners {name}, % of choices", seen[name][1], ours, 1))
    return result


if __name__ == "__main__":
    sys.path.insert(0, str(HERE.parent))
    from report import Figure, write

    download(URL, SURVEY)
    write(
        HERE / "result.md",
        "Heating systems in French houses: ours against the choices observed",
        SURVEY,
        "`reformlab.investment.model`",
        [
            Figure(*figure, "Trelo, figure 3" if i < 4 else "tabulated")
            for i, figure in enumerate(figures(observed(SURVEY)))
        ],
    )
