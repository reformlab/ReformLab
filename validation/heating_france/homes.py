# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Put ``fr-households-2019`` together in a few hundred types, to study the choice of a heating system.

Its houses heated with gas are put together by tenth, tenure, number of persons and region, its other homes by
tenth, dwelling, heating and number of persons. A type holds their means. Neither ``fr-households-2019`` nor
these types are in the repository: they are written in ``~/.reformlab/validation``.

    uv run python examples/populations/fr_households_2019.py FOLDER FILES
    uv run python validation/heating_france/homes.py FOLDER
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pa_csv
import pyarrow.parquet as pq

from reformlab.data.weights import household_tenths
from reformlab.population.synthesis import output_of

HOMES = Path.home() / ".reformlab" / "validation" / "heating-france-homes"
PARIS_REGION = ["75", "77", "78", "91", "92", "93", "94", "95"]
AT_LEAST = 10  # homes of the census in a type
MEANS = ("income", "consumption_units", "energy_transport_fuel", "energy_transport_diesel")
MEANS += ("energy_natural_gas", "energy_heating_fuel")


def types_of(homes: pa.Table) -> pa.Table:
    """Return one row for each type of home."""
    gas_house = pc.and_(pc.equal(homes["dwelling"], "house"), pc.equal(homes["heating"], "gas"))
    rented = pc.is_in(homes["tenure"], pa.array(["private tenant", "social tenant"]))
    in_paris_region = pc.is_in(homes["department"], pa.array(PARIS_REGION))
    weight = homes["household_weight"]
    keys = {
        "tenth": pa.array(household_tenths(homes)),
        "dwelling": homes["dwelling"],
        "heating": homes["heating"],
        "tenure": pc.if_else(gas_house, pc.if_else(rented, homes["tenure"], "owner"), "any"),
        "department": pc.if_else(gas_house, pc.if_else(in_paris_region, "77", "59"), "any"),
        "persons": pc.min_element_wise(homes["persons"], 5),
    }
    sums = {name: pc.multiply(homes[name], weight) for name in MEANS}
    table = pa.table({**keys, **sums, "household_weight": weight})
    wanted = [*((name, "sum") for name in (*MEANS, "household_weight")), ("household_weight", "count")]
    types = (
        table.group_by([*keys], use_threads=False).aggregate(wanted).sort_by([(k, "ascending") for k in keys])
    )

    all_homes = types["household_weight_sum"].to_numpy()
    kept = types["household_weight_count"].to_numpy() >= AT_LEAST
    group = np.unique(
        [f"{t} {d} {h}" for t, d, h in zip(*(types[k].to_pylist() for k in [*keys][:3]), strict=True)],
        return_inverse=True,
    )[1]
    with np.errstate(divide="ignore"):  # very few homes are in a group without any type kept
        raised = np.bincount(group, all_homes) / np.bincount(group, all_homes * kept)
    means = {name: pc.divide(types[f"{name}_sum"], types["household_weight_sum"]) for name in MEANS}
    weights = pa.array(np.round(all_homes * raised[group], 1))
    result = pa.table({**{k: types[k] for k in keys}, "household_weight": weights, **means}).filter(kept)
    print(f"{result.num_rows} types; left out: {1 - (all_homes * kept).sum() / all_homes.sum():.2%} of homes")
    numbers = pa.array(range(1, result.num_rows + 1))
    return result.drop_columns(["tenth"]).add_column(0, "household_id", numbers)


def main(folder: Path) -> None:
    """Write the types, and what they are."""
    HOMES.mkdir(parents=True, exist_ok=True)
    types = types_of(pq.read_table(folder / "data.parquet"))
    for i, name in enumerate(types.column_names):
        if name in MEANS:
            types = types.set_column(i, name, pc.round(types[name], 3))
    pa_csv.write_csv(types, HOMES / "data.csv")
    recipe = {
        "id": HOMES.name,
        "title": {"en": "Homes of France in 2019, by type", "fr": "Logements de France en 2019, par type"},
        "description": {
            "en": "fr-households-2019 as a few hundred types. Homes are told apart by tenth, dwelling, "
            "heating and number of persons (5 or more together), houses on gas also by tenure and region: "
            f"the others have 'any' there. A type seen in fewer than {AT_LEAST} "
            "homes of the census is left out, and the others of its tenth stand for it. Department 77 "
            "stands for the Paris region, 59 for the rest. Those housed for free are counted with owners.",
            "fr": "fr-households-2019 en quelques centaines de types. Les logements sont distingués "
            "par dixième, type de logement, chauffage et nombre de personnes (5 ou plus ensemble), les "
            "maisons au gaz aussi par statut d'occupation et région : les autres y ont « any ». Un type "
            f"vu dans moins de {AT_LEAST} logements du recensement est écarté, et les autres de son dixième "
            "le représentent. Le département 77 représente l'Île-de-France, le 59 le reste de la France. Les "
            "ménages logés gratuitement sont comptés avec les propriétaires.",
        },
        "years": [2019],
        "output": output_of(HOMES / "data.csv", types),
    }
    (HOMES / "recipe.json").write_text(
        json.dumps(recipe, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: homes.py FOLDER, where fr_households_2019.py wrote its population")
    main(Path(sys.argv[1]))
