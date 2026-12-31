# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What the State paid for heating works in France in 2024: the decision of ``fr-types-2019`` against it.

The tolerances were written in ``published.json`` before any calculation. Two kinds of checks:

- **the scale of 2024.** SDES gives the files of each tenth of households and the number of each work. We put
  every owner of a tenth in an income class of the aid, from the tax income of the home and the number of
  persons, and pay the amounts of 2024. Every tenth is supposed to do the same works. This says if incomes
  are right, not who asks for the aid: this is given;
- **the choices.** The decision says who replaces a boiler and by what. Its constants are read on the choices
  of 2022 and 2023 with the aid of these years, not with that of today. Ours: the owners under the ceilings
  who take a heat pump in place of a gas or oil boiler.

The files of all works are compared with our heat pumps: those with a heat pump are not published by tenth.
With the ceilings of the Paris region for every home, printed at the end, all five checks fail.

    uv run python validation/heating_aid_2024/study.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow.parquet as pq

from reformlab.data.weights import household_tenths
from reformlab.investment import load_decisions, with_variant
from reformlab.investment.model import Model, Year
from reformlab.investment.model import Path as Years
from reformlab.investment.run import columns_read
from reformlab.investment.situations import Situations

HERE = Path(__file__).resolve().parent
POPULATION = HERE.parents[1] / "data" / "populations" / "fr-types-2019"
PUBLISHED: dict[str, dict[str, Any]] = json.loads((HERE / "published.json").read_text(encoding="utf-8"))
SCALE = PUBLISHED["scale_of_2024"]
HEAT_PUMP = "air to water heat pump"
# Aid of energy suppliers for a heat pump: the example of the guide of April 2022, source in published.json
SUPPLIERS: dict[str, float] = PUBLISHED["suppliers_in_2022"]["value"]


def values_of(ceilings: dict[str, dict[str, int]]) -> dict[str, Any]:
    """Return the values of the decision for the aid of 2022 to 2024, in the incomes of the population."""
    return {
        **{f"{name.replace(' ', '_')}_ceiling": by_size for name, by_size in ceilings.items()},
        "income_ratio": 1,
        "state_aid": {**SCALE["works"][HEAT_PUMP]["aid"], "higher": 0},
        # An amount in EUR in place of certificates: so many of them, at 1 EUR each
        "certificate_multiplier": dict.fromkeys(SUPPLIERS, 0),
        "fixed_certificates": SUPPLIERS,
        "most_certificates": SUPPLIERS,
        "certificate_price": dict.fromkeys(SUPPLIERS, 1),
    }


class Homes:
    """The homes of ``fr-types-2019`` under the scale of 2024."""

    def __init__(self, ceilings: dict[str, dict[str, int]] | None = None) -> None:
        """Put each home in a tenth and an income class. ``ceilings``: None for those outside Paris."""
        heating = next(one for one in load_decisions(POPULATION) if one.id == "heating")
        self.decision = with_variant(heating, {"set": values_of(ceilings or SCALE["highest_income"])})
        table = pq.read_table(POPULATION / "data.parquet")
        self.weights = table["household_weight"].to_numpy()
        self.rows = Situations.of(columns_read(table, [self.decision]), self.weights)
        self.tenth = np.asarray(household_tenths(table))
        columns = self.rows.columns
        self.entitled = (columns["tenure"] == "owner") & (columns["aid_class"] != "higher")

    def by_tenth(self, counted: np.ndarray) -> np.ndarray:
        """Return the sum of ``counted`` over the homes of each tenth."""
        return np.bincount(self.tenth, counted, minlength=11)[1:]

    def mean_aid(self) -> np.ndarray:
        """Return the mean aid of each work among the owners entitled of each tenth: tenths, then works."""
        owners = self.weights * self.entitled
        given = [work["aid"] for work in SCALE["works"].values()]
        paid = [
            self.by_tenth(owners * [{**aid, "higher": 0}[name] for name in self.rows.columns["aid_class"]])
            for aid in given
        ]
        return np.stack(paid, axis=1) / self.by_tenth(owners)[:, None]

    def heat_pumps(self) -> np.ndarray:
        """Return how many heat pumps with an aid of the State each home buys in a year."""
        (way,) = self.decision.ways
        model = Model([self.decision], self.rows.columns, self.weights)
        rows = self.rows.where(self.decision.who.met(self.rows))
        chances = model.chances(self.decision, way, rows, Year(None, rows, Years()))
        pump = [option.id for option in way.options].index("heat_pump")
        bought = np.zeros(len(self.weights))
        bought[rows.household] = rows.weight * way.rate.read(rows) * chances[:, pump]
        return bought * self.entitled


def obtained(ceilings: dict[str, dict[str, int]] | None = None) -> dict[str, np.ndarray]:
    """Return what ReformLab gives for each figure of ``published.json``: one value, or one by tenth."""
    homes = Homes(ceilings)
    files = np.array(PUBLISHED["files_by_tenth"]["value"]) / 100
    number = np.array([work["number"] for work in SCALE["works"].values()])
    aid = homes.mean_aid()
    by_work, by_file = files @ aid, aid @ number / number.sum()
    pumps = homes.by_tenth(homes.heat_pumps())
    return {
        "heat_pump_aid": by_work[list(SCALE["works"]).index(HEAT_PUMP)],
        "heating_works": by_work @ number / 1e6,
        "heat_pumps_a_year": pumps.sum(),
        "aid_by_tenth": by_file / (files @ by_file),
        "files_by_tenth": 100 * pumps / pumps.sum(),
    }


def missed(ours: dict[str, np.ndarray]) -> dict[str, float]:
    """Return the gap of each check out of its tolerance: 1.5 is half as much again as what is allowed."""
    gaps = {
        name: np.abs(value - np.array(PUBLISHED[name]["value"])) / PUBLISHED[name]["tolerance"]
        for name, value in ours.items()
        if name != "aid_by_tenth"
    }
    gaps["files_by_tenth"] = gaps["files_by_tenth"].mean()
    profile = np.array(PUBLISHED["aid_by_tenth"]["value"])
    in_each = np.abs(ours["aid_by_tenth"] / profile - 1) / PUBLISHED["aid_by_tenth"]["tolerance"]
    gaps |= {f"aid_by_tenth, tenth {i}": gap for i, gap in enumerate(in_each, 1)}
    return {name: float(gap) for name, gap in gaps.items() if gap > 1}


def _verdict(passed: bool, tolerance: str) -> str:
    return f"{'within' if passed else '**out of**'} the tolerance of {tolerance}"


def figures(ours: dict[str, np.ndarray]) -> list[tuple[str, float, float, int, str]]:
    """Return one line for each figure: label, published value, ours, decimals, and if the check passes."""
    decimals = {"heat_pump_aid": 0, "heat_pumps_a_year": 0, "heating_works": 1, "aid_by_tenth": 2}
    lines = []
    for name, values in ours.items():
        published, tolerance = np.atleast_1d(PUBLISHED[name]["value"]), PUBLISHED[name]["tolerance"]
        for i, (theirs, value) in enumerate(zip(published, np.atleast_1d(values), strict=True), 1):
            gap, allowed = value / theirs - 1, tolerance if name == "aid_by_tenth" else tolerance / theirs
            said = f"{gap:+.1%}, {_verdict(abs(gap) <= allowed, f'{allowed:.0%}')}"
            lines.append(
                (
                    PUBLISHED[name]["label"] + (f", tenth {i}" if len(published) > 1 else ""),
                    float(theirs),
                    float(value),
                    decimals.get(name, 1),
                    "SDES; judged on the last line" if name == "files_by_tenth" else f"SDES; {said}",
                )
            )
    files = PUBLISHED["files_by_tenth"]
    gap = float(np.abs(ours["files_by_tenth"] - np.array(files["value"])).mean())
    said = _verdict(gap <= files["tolerance"], f"{files['tolerance']} points")
    lines.append(("2024, files by tenth, mean gap of the ten tenths, points", 0.0, gap, 1, said))
    return lines


if __name__ == "__main__":
    sys.path.insert(0, str(HERE.parent))
    from report import Figure, write

    central = obtained()
    write(
        HERE / "result.md",
        "Aid of the State for heating works in France in 2024: ours against published figures",
        HERE / "published.json",
        "`reformlab.investment.model`, on `fr-types-2019`",
        [Figure(*line) for line in figures(central)],
    )
    everywhere = obtained(SCALE["highest_income_paris_region"])
    for name, ours in (("Ceilings outside Paris", central), ("Ceilings of Paris for all", everywhere)):
        print(name, "- gap over tolerance:", missed(ours))
        print({key: np.round(value, 2).tolist() for key, value in ours.items()})
