# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The French energy voucher of 2021 against the published figures: who has one, and how much it costs.

Published:

- DREES, Minima sociaux et prestations sociales 2022, sheet 35, page 280: 5,887,100 households, 148 EUR on
  average, shares by income and by size. Ours are those of mainland France: the published number loses
  271,500 vouchers, 35.3 % (page 282) of the 769,000 homes overseas of the census of 2020. This is our
  calculation, with the same mean voucher.
- Cour des comptes, Le chèque énergie, February 2022, table 12, page 63: the share of each tenth with a
  voucher. It is not a count but the result of another model, Prometheus, for the voucher of 2019.

The addresses are in ``design/lot-10/sources.tsv``, the figures in ``published.csv``, with the tolerances,
set before any calculation: in %, or in points for the shares of the vouchers.

The population is that of ``fr-types-2019``, before it is joined to the energy of the households, with the
rule and the incomes of 2021: the income of the whole home, in 2019.

    uv run python validation/energy_voucher_2021/study.py    # no download, a few seconds
"""

from __future__ import annotations

import csv
import sys
from functools import cache
from pathlib import Path

import numpy as np
import pyarrow as pa

HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parents[1]
if (builders := str(REPOSITORY / "examples" / "populations")) not in sys.path:
    sys.path.insert(0, builders)

from french_figures import DECILES_2017, figures_by_tenth  # noqa: E402
from tax_income_of_homes import (  # noqa: E402
    CEILINGS_2021,
    LIMITS,
    UNITS,
    Choices,
    homes_by_tax_income,
    incomes_between,
)

from reformlab.computation.types import PopulationData  # noqa: E402
from reformlab.interfaces.api import ScenarioConfig, run_scenario  # noqa: E402

YEAR = 2021
# The scale of 2025 with the ceilings of 2021: the amounts are the same
CHANGES = {f"ceiling_{rank}": ceiling for rank, ceiling in enumerate(CEILINGS_2021, start=1)}
SCALE_OF_2021 = {"rate_schedule": {YEAR: 1.0}, "changes": CHANGES}
_PUBLISHERS = {"L": "DREES", "M": "Cour des comptes, a model"}
_LABELS = {
    "households": "Households entitled to the voucher",
    "spending": "Cost if all of them receive it",
    "mean": "Mean voucher",
    **{f"band_{band}": f"Band {band} of income, from the lowest" for band in range(1, 5)},
    "size_1": "Persons alone",
    "size_2": "Households of 2 or 3 persons",
    "size_3": "Households of 4 persons or more",
    **{f"tenth_{tenth}": f"Households of tenth {tenth} with a voucher" for tenth in range(1, 4)},
}


def homes(same_rank: float = 1.0) -> pa.Table:
    """Return the homes of mainland France with the tax income of 2019, as a user could upload them.

    ``same_rank`` is the correlation between their ranks by declared and by disposable income.
    """
    rule_of_2021 = Choices(contract_holder=False, incomes_of_2023=False, same_rank=same_rank)
    number = homes_by_tax_income(rule_of_2021)[0]
    tenth, size, cell = np.nonzero(number)
    living = figures_by_tenth(DECILES_2017 / "published_by_decile.csv")["standard_of_living_eur"]
    return pa.table(
        {
            "household_id": np.arange(1, len(tenth) + 1),
            "household_weight": number[tenth, size, cell],
            "income": living[tenth],  # by consumption unit: it only sorts the households here
            "tax_income": incomes_between(LIMITS)[cell] * UNITS[size],
            "tax_units": UNITS[size],
        }
    )


@cache
def obtained(same_rank: float = 1.0) -> dict[str, float]:
    """Return our figures, under the names of ``published.csv``."""
    table = homes(same_rank)
    scenario = ScenarioConfig("energy-voucher-france", SCALE_OF_2021, YEAR, YEAR)
    run = run_scenario(scenario, population=PopulationData.from_table(table)).panel_output.table
    weights, voucher = table["household_weight"].to_numpy(), run["energy_voucher"].to_numpy()
    entitled = weights * (voucher > 0)
    units, income = table["tax_units"].to_numpy(), table["income"].to_numpy()
    band = np.digitize(table["tax_income"].to_numpy() / units, CEILINGS_2021)
    size, tenth = np.searchsorted(UNITS, units), np.unique(income, return_inverse=True)[1]
    count = entitled.sum()
    return {
        "households": count / 1e3,
        "spending": weights @ voucher / 1e6,
        "mean": weights @ voucher / count,
        **{f"band_{i + 1}": 100 * entitled[band == i].sum() / count for i in range(4)},
        **{f"size_{i + 1}": 100 * entitled[size == i].sum() / count for i in range(3)},
        **{f"tenth_{i + 1}": 100 * entitled[tenth == i].sum() / weights[tenth == i].sum() for i in range(3)},
    }


def published() -> dict[str, dict[str, str]]:
    """Return the lines of ``published.csv``, by key."""
    with (HERE / "published.csv").open(encoding="utf-8") as file:
        return {row["key"]: row for row in csv.DictReader(file)}


def allowed(row: dict[str, str]) -> float:
    """Return the tolerance of a line as a share of the published value."""
    return float(row["tolerance"]) if row["tolerance"] else float(row["points"]) / float(row["value"])


def figures() -> list[tuple[str, float, float, int, str]]:
    """Return each figure: its name, the published value, ours, the decimals, and its origin."""
    ours, lines = obtained(), []
    for key, row in published().items():
        value = float(row["value"])
        gap = ours[key] / value - 1
        limit = f"{float(row['tolerance']):.0%}" if row["tolerance"] else f"{row['points']} points"
        verdict = "within" if abs(gap) <= allowed(row) else "**out of**"
        how = f"{_PUBLISHERS[row['source']]}; {gap:+.1%}, {verdict} the tolerance of {limit}"
        decimals = 0 if key in ("households", "spending") else 1
        lines.append((f"{_LABELS[key]}, {row['unit']}", value, ours[key], decimals, how))
    return lines


if __name__ == "__main__":
    sys.path.insert(0, str(HERE.parent))
    from report import Figure, write

    write(
        HERE / "result.md",
        "French energy voucher of 2021: ours against the published figures",
        REPOSITORY / "data" / "populations" / "fr-types-2019" / "homes_2020.parquet",
        "ReformLab, `run_scenario` with the policy `energy-voucher-france` and the ceilings of 2021",
        [Figure(*figure) for figure in figures()],
    )
