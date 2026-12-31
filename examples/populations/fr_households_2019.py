# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Build ``fr-households-2019`` from the mobility survey of SDES and the census of INSEE.

Each of the 13,825 households of the survey, with its real cars and kilometres, is split
between the homes and heatings observed in the census among households like it: about
485,000 lines for 29 million households. Each line then gets one tax income, drawn among homes
like it, for the energy voucher. The steps after the cars are those of
``fr_types_2019.py``, and so are the sources, the limits and the assumptions: see
``data/populations/fr-types-2019/_sources.md``.

The result is not in the repository, because it follows a survey line by line. The choice of a heating system,
in ``fr-households-2019/decisions``, goes with it.

Run: ``uv run python examples/populations/fr_households_2019.py FOLDER [DOWNLOADS]``

It downloads 555 MB the first time, into ``~/.reformlab/downloads`` unless DOWNLOADS is given.
"""

from __future__ import annotations

import shutil
import sys
import zipfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pa_csv
import pyarrow.parquet as pq
from energy_voucher_recipe import POLICY, entitled, in_a_cell, with_the_voucher
from fr_households_steps import FOLDER as TYPES
from fr_households_steps import (
    FUEL_NAMES,
    FUELS,
    RANGE_OF_LITRES,
    SHARED_SOURCES,
    SURFACES,
    VALUES,
    add_heating_and_income,
    heating_checks,
    known_gaps,
    shared_assumptions,
    shared_variants,
    shared_warnings,
)
from french_figures import SOURCES, carbon_tax_checks
from tax_income_of_homes import draw_tax_income

from reformlab.data.weights import WEIGHT_COLUMN
from reformlab.population.download import download
from reformlab.population.synthesis import Assumption, Check, Figure, Recipe, Source, Step
from reformlab.text import Text

ID = "fr-households-2019"
SEED = 2026  # of the only random draw: the tax income of each line
DOWNLOADS = Path.home() / ".reformlab" / "downloads"
# What makes a household of the census like one of the survey, the most important first.
# Cars and persons are capped, so that the groups are not too small.
_CARS, _PERSONS = "cars (up to 2)", "persons (up to 5)"
KEYS = {
    "department": Text("department", "département"),
    "tenure": Text("tenure", "statut d'occupation"),
    _CARS: Text("number of cars (up to 2)", "nombre de voitures (jusqu'à 2)"),
    _PERSONS: Text("number of persons (up to 5)", "nombre de personnes (jusqu'à 5)"),
    "age_band": Text("age", "âge"),
}
_HOME = ("dwelling", "heating", "surface_band")

_CAR_ENERGY = {
    "1": "petrol",
    "2": "diesel",
    "3": "LPG or natural gas",
    "4": "hybrid",
    "5": "electric",
}
# The words shown for the values of the columns that ``fr-types-2019`` does not have.
_VALUES = {
    "tenure": {
        "owner": Text("owner", "propriétaire"),
        "social tenant": Text("social tenant", "locataire du parc social"),
        "private tenant": Text("private tenant", "locataire du parc privé"),
        "free of charge": Text("free of charge", "logé gratuitement"),
    },
    "age_band": {
        "under 40": Text("under 40", "moins de 40 ans"),
        "40 to 64": Text("40 to 64", "40 à 64 ans"),
        "65 or more": Text("65 or more", "65 ans ou plus"),
    },
    "commune_density": {
        "dense": Text("dense", "dense"),
        "intermediate": Text("intermediate", "intermédiaire"),
        "low": Text("low", "peu dense"),
        "very low": Text("very low", "très peu dense"),
    },
    "main_car_energy": {
        "petrol": FUEL_NAMES["petrol"],
        "diesel": FUEL_NAMES["diesel"],
        "LPG or natural gas": Text("LPG or natural gas", "GPL ou gaz naturel"),
        "hybrid": Text("hybrid", "hybride"),
        "electric": Text("electric", "électrique"),
        "unknown": Text("unknown", "inconnue"),
        "none": Text("no car", "pas de voiture"),
    },
}
# A declared consumption outside these litres per 100 km is a code ("does not know") or an error.
_PLAUSIBLE_LITRES = (3.0, 15.0)
_MEAN_KM = Text("mean kilometres", "kilomètres en moyenne")
_MEAN_LITRES = Text("mean litres per 100 km", "litres aux 100 km en moyenne")


def read_survey(path: Path) -> tuple[pa.Table, Step]:
    """Return one line per household of the survey, with its litres and the car that drives most."""
    with zipfile.ZipFile(path) as archive:
        homes = _read(
            archive,
            "tcm_men_public_V3.csv",
            ",",
            "ident_men pond_menC decile_rev_uc COEFFUC NPERS DEP_RES STOC PROPRI AGEPR DENSITECOM_RES",
        )
        cars = _read(
            archive,
            "q_voitvul_public_V3.csv",
            ";",
            "IDENT_MEN pond_veh energie_agrege energie_fin KVROUL KVKM1ANV KVCONS age ANNEE_acq",
        )
    cars = cars.filter(pc.not_equal(cars["pond_veh"], ""))
    count = homes.num_rows
    owner = pc.index_in(cars["IDENT_MEN"], value_set=homes["ident_men"]).to_numpy()

    energy, detail = _text(cars["energie_agrege"]), _text(cars["energie_fin"])
    burnt = {
        "diesel": (energy == "2") | (detail == "GH"),
        "petrol": ((energy == "1") | (energy == "4")) & (detail != "GH"),
    }
    without_fuel = np.isin(energy, ["3", "5"])
    unknown = ~(burnt["petrol"] | burnt["diesel"] | without_fuel)
    driven = _text(cars["KVROUL"]) != "2"
    car_weights, km, litres_100 = (_numbers(cars[name]) for name in ("pond_veh", "KVKM1ANV", "KVCONS"))
    low, high = _PLAUSIBLE_LITRES
    litres_100[~((litres_100 >= low) & (litres_100 <= high))] = np.nan

    # A car of unknown energy counts as a part petrol, a part diesel car, like the known ones.
    known = {fuel: float(car_weights[cars_of].sum()) for fuel, cars_of in burnt.items()}
    litres: dict[str, np.ndarray] = {}
    means: list[Figure] = []
    for fuel, cars_of in burnt.items():
        part = np.where(cars_of, 1.0, np.where(unknown, known[fuel] / sum(known.values()), 0.0))
        filled = []
        in_words = FUEL_NAMES[fuel]
        for name, values in ((_MEAN_KM, km), (_MEAN_LITRES, litres_100)):
            answered = cars_of & ~np.isnan(values)
            mean = float(np.average(values[answered], weights=car_weights[answered]))
            label = Text(f"{name.en}, {in_words.en}", f"{name.fr}, {in_words.fr}")
            means.append(Figure(label, round(mean, 2)))
            filled.append(np.where(np.isnan(values), mean, values))
        burnt_by_car = part * driven * filled[0] * filled[1] / 100
        litres[FUELS[fuel]] = np.bincount(owner, burnt_by_car, minlength=count)

    # The car that drives most: the one that a purchase would replace first.
    order = np.lexsort((np.arange(len(owner)), -np.nan_to_num(km), owner))
    with_car, first = np.unique(owner[order], return_index=True)
    main_car = np.full(count, -1)
    main_car[with_car] = order[first]
    has_car = main_car >= 0

    def of_main_car(values: np.ndarray) -> pa.Array:
        chosen = np.where(has_car, values[main_car], np.nan)
        return pa.array(chosen, mask=np.isnan(chosen))

    tenure = np.select(
        [np.isin(_text(homes["STOC"]), ["1", "2", "3"]), _text(homes["STOC"]) == "5"],
        ["owner", "free of charge"],
        np.where(_text(homes["PROPRI"]) == "2", "social tenant", "private tenant"),
    )
    age = _numbers(homes["AGEPR"])
    car_energy = _text(_recode(cars["energie_agrege"], _CAR_ENERGY, "unknown"))
    number_of_cars = np.bincount(owner, minlength=count)
    counted = driven & ~without_fuel
    households = pa.table(
        {
            WEIGHT_COLUMN: _numbers(homes["pond_menC"]),
            "income_decile": _numbers(homes["decile_rev_uc"]).astype(np.int64),
            "consumption_units": _numbers(homes["COEFFUC"]),
            **litres,
            "persons": _numbers(homes["NPERS"]).astype(np.int64),
            "cars": number_of_cars,
            "tenure": tenure,
            "age_band": np.select([age >= 65, age >= 40], ["65 or more", "40 to 64"], "under 40"),
            "department": homes["DEP_RES"],
            "commune_density": _recode(
                homes["DENSITECOM_RES"], {"1": "dense", "2": "intermediate", "3": "low", "4": "very low"}
            ),
            "main_car_energy": np.where(has_car, car_energy[main_car], "none"),
            "main_car_age_years": of_main_car(np.round(_numbers(cars["age"]) / 12, 1)),
            "main_car_acquired": pc.cast(of_main_car(_numbers(cars["ANNEE_acq"])), pa.int64()),
            "main_car_km": of_main_car(np.round(km)),
            "main_car_litres_per_100km": of_main_car(litres_100),
            "survey_household": homes["ident_men"],
        }
    )
    step = Step(
        Text("Litres = kilometres x litres per 100 km", "Litres = kilomètres x litres aux 100 km"),
        Text(
            "One line per household of the survey (A), with the litres of all its cars. A missing "
            "answer is replaced by the mean of the cars with the same energy, and a car of unknown energy "
            "counts as part petrol, part diesel, like the others.",
            "Une ligne par ménage de l'enquête (A), avec les litres de toutes ses voitures. Une réponse "
            "manquante est remplacée par la moyenne des voitures de même énergie, et une voiture d'énergie "
            "inconnue compte pour partie comme essence et pour partie comme gazole, à l'image des autres.",
        ),
        [
            Figure(Text("households", "ménages"), count),
            Figure(Text("cars", "voitures"), cars.num_rows),
            Figure(
                Text(
                    "cars whose litres per 100 km were replaced",
                    "voitures dont les litres aux 100 km sont remplacés",
                ),
                int((np.isnan(litres_100) & counted).sum()),
            ),
            Figure(
                Text("cars whose kilometres were replaced", "voitures dont les kilomètres sont remplacés"),
                int((np.isnan(km) & counted).sum()),
            ),
            Figure(
                Text("cars of unknown energy", "voitures d'énergie inconnue"), int((unknown & driven).sum())
            ),
            Figure(
                Text("cars without petrol or diesel", "voitures sans essence ni gazole"),
                int((without_fuel & driven).sum()),
            ),
            Figure(
                Text("cars not driven in the year", "voitures qui n'ont pas roulé dans l'année"),
                int((~driven).sum()),
            ),
            *means,
        ],
    )
    return households, step


def read_census(path: Path) -> tuple[pa.Table, Step]:
    """Count the main homes of mainland France by household, kind of home, heating and surface.

    The census stops at 3 cars, which mean "3 or more".
    """
    codes = ["STOCD", "VOIT", "INPER", "AGEMEN8", "TYPL", "CMBL", "SURF"]
    file = pq.ParquetFile(path)
    parts = []
    for number in range(file.num_row_groups):
        homes = file.read_row_group(number, columns=[*codes, "COMMUNE", "CATL", "METRODOM", "IPONDL"])
        homes = homes.filter((pc.field("CATL") == "1") & (pc.field("METRODOM") == "M"))
        homes = homes.append_column("department", pc.utf8_slice_codeunits(homes["COMMUNE"], 0, 2))
        parts.append(
            homes.group_by(["department", *codes], use_threads=False).aggregate(
                [("IPONDL", "sum"), ("IPONDL", "count")]
            )
        )
    cells = pa.concat_tables(parts)
    tenures = {
        "10": "owner",
        "21": "private tenant",
        "22": "social tenant",
        "23": "private tenant",
        "30": "free of charge",
    }
    ages = {"65": "65 or more", "80": "65 or more", "40": "40 to 64", "55": "40 to 64"}
    named = pa.table(
        {
            "department": cells["department"],
            "tenure": _recode(cells["STOCD"], tenures),
            "cars": pc.cast(cells["VOIT"], pa.int64()),
            "persons": pc.cast(cells["INPER"], pa.int64()),
            "age_band": _recode(cells["AGEMEN8"], ages, "under 40"),
            "dwelling": _recode(cells["TYPL"], {"1": "house"}, "flat"),
            # Bottled and tank gas goes with oil products, as in the energy balance.
            "heating": _recode(cells["CMBL"], {"2": "gas", "3": "oil", "5": "oil"}, "other"),
            "surface_band": _recode(cells["SURF"], dict(zip("1234567", SURFACES, strict=True))),
            "count": cells["IPONDL_sum"],
            "rows": cells["IPONDL_count"],
        }
    )
    counted = _count(named, ["department", "tenure", "cars", "persons", "age_band", *_HOME])
    step = Step(
        Text("Count homes", "Comptage des logements"),
        Text(
            "The census file (C) is reduced to a table: main homes of mainland France by department, tenure, "
            "cars, persons, age of the reference person, house or flat, heating energy and surface band.",
            "Le fichier du recensement (C) est réduit à un tableau : résidences principales de France "
            "métropolitaine par département, statut d'occupation, nombre de voitures, nombre de personnes, "
            "âge de la personne de référence, maison ou appartement, énergie de chauffage et tranche de "
            "surface.",
        ),
        [
            Figure(Text("census lines", "lignes du recensement"), file.metadata.num_rows),
            Figure(Text("main homes read", "résidences principales lues"), pc.sum(counted["rows"]).as_py()),
            Figure(
                Text("main homes, weighted", "résidences principales, pondérées"),
                round(pc.sum(counted["count"]).as_py()),
            ),
            Figure(Text("lines of the table", "lignes du tableau"), counted.num_rows),
        ],
    )
    return counted, step


def national_shares(census: pa.Table) -> pa.Table:
    """The table that ``fr-types-2019`` uses: homes by number of cars only."""
    counted = _count(census, ["cars", *_HOME])
    return counted.set_column(counted.column_names.index("count"), "count", pc.round(counted["count"]))


@dataclass(frozen=True)
class Build:
    """What the two files give. ``homes`` counts those of the census by group of ``KEYS``."""

    table: pa.Table
    steps: list[Step]
    households: pa.Table
    homes: pa.Table
    national_shares: pa.Table


def build(survey: Path, census: Path) -> Build:
    """Compute the population from the two files."""
    households, survey_step = read_survey(survey)
    homes, census_step = read_census(census)
    capped, counted = _with_capped_keys(households), _count(_with_capped_keys(homes), [*KEYS, *_HOME])
    table, steps = add_heating_and_income(capped, counted, KEYS)
    return Build(
        table.drop_columns([_CARS, _PERSONS]),
        [survey_step, census_step, *steps],
        capped,
        counted,
        national_shares(homes),
    )


def recipe_of(
    table: pa.Table, steps: Sequence[Step], sources: Sequence[Source], warnings: Sequence[Text]
) -> Recipe:
    """Describe the population, and compare it with the published amounts."""
    return Recipe(
        id=ID,
        title=Text("French households, 2019", "Ménages français, 2019"),
        description=Text(
            "The 13,825 households of the mobility survey of 2018-2019, with their cars and "
            "kilometres, each split between the homes and heatings of similar households in the census. A "
            "line stands for up to 4,000 households of mainland France, and half of the lines for less than "
            "11.",
            "Les 13\u00a0825 ménages de l'enquête mobilité de 2018-2019, avec leurs voitures et leurs "
            "kilomètres, chacun réparti entre les logements et les chauffages de ménages semblables du "
            "recensement. Une ligne représente jusqu'à 4\u00a0000 ménages de France métropolitaine, et la "
            "moitié des lignes moins de 11.",
        ),
        years=[2019],
        sources=[*sources, *(SOURCES[name] for name in SHARED_SOURCES)],
        steps=steps,
        assumptions=[
            Assumption(
                "litres_per_100km",
                Text(
                    "Fuel used by a car whose household does not know it",
                    "Consommation d'une voiture quand son ménage ne la connaît pas",
                ),
                [figure for figure in steps[0].counts if figure.label.en.startswith(_MEAN_LITRES.en)],
                None,
                RANGE_OF_LITRES,
                source=Text(
                    "A: mean of the cars with the same energy whose household answered",
                    "A : moyenne des voitures de même énergie dont le ménage a répondu",
                ),
                assumption=Text(
                    "An answer below 3 or above 15 litres counts as none.",
                    "Une réponse inférieure à 3 litres ou supérieure à 15 litres compte comme une absence "
                    "de réponse.",
                ),
            ),
            *shared_assumptions(
                Text(
                    "same shares among census households of the same department, tenure, number of cars, "
                    "number of persons and age",
                    "mêmes parts pour les ménages du recensement de même département, statut d'occupation, "
                    "nombre de voitures, nombre de personnes et âge",
                ),
                Text(
                    "from the same shares for all households to these groups",
                    "des mêmes parts pour tous les ménages à ces groupes",
                ),
            ),
        ],
        checks=[
            *carbon_tax_checks(table, table["income_decile"].to_numpy(), known_gaps()),
            *heating_checks(table),
        ],
        warnings=[*shared_warnings(), *warnings],
        values={**VALUES, **_VALUES},
    )


def about_the_voucher(table: pa.Table) -> tuple[Step, list[Check], list[Text], Text]:
    """Say how each line got a tax income, and what the result is worth."""
    step = Step(
        Text("Draw a tax income for each line", "Tirage d'un revenu fiscal pour chaque ligne"),
        in_a_cell(
            Text(
                "Each line gets the cell of tax income and the size of the tax household of one home of the "
                "census, drawn among those of the same tenth, number of persons (up to 5), tenure and age of "
                "the reference person.",
                "Chaque ligne reçoit la tranche de revenu fiscal et la taille du foyer fiscal d'un logement "
                "du recensement, tiré parmi ceux du même dixième, nombre de personnes (jusqu'à 5), statut "
                "d'occupation et âge de la personne de référence.",
            )
        ),
        [Figure(Text("lines", "lignes"), table.num_rows)],
        seed=SEED,
    )
    here, there = (
        entitled(households)[1].sum() for households in (table, pq.read_table(TYPES / "data.parquet"))
    )
    join = Check(
        Text(
            "Households entitled to the energy voucher in 2025",
            "Ménages ayant droit au chèque énergie en 2025",
        ),
        round(float(here) / 1e3, 1),
        round(float(there) / 1e3, 1),
        Text("thousand households", "milliers de ménages"),
        Text("our calculation on fr-types-2019", "notre calcul sur fr-types-2019"),
        0.02,
        Text(
            "Known error, not corrected. The households of the survey do not have quite the sizes, tenures "
            "and ages of the homes of the census. Four draws gave 1.8 to 2.8 % fewer households.",
            "Erreur connue, non corrigée. Les ménages de l'enquête n'ont pas tout à fait les tailles, "
            "statuts d'occupation et âges des logements du recensement. Quatre tirages ont donné de 1,8 à "
            "2,8 % de ménages en moins.",
        ),
        POLICY,
        ours=True,
    )
    precision = Text(
        "Energy voucher: a ceiling moved by less than 50 EUR by tax unit means nothing here. Compared "
        "with a calculation every 10 EUR, the effect of a move of 50 to 250 EUR is right to within 35,000 "
        "households and 4 million EUR. This is on top of the range.",
        "Chèque énergie : déplacer un plafond de moins de 50 € par unité ne veut rien dire ici. Par "
        "rapport à un calcul tous les 10 €, l'effet d'un déplacement de 50 à 250 € est juste à "
        "35\u00a0000 ménages et 4 millions d'euros près. Cette erreur s'ajoute à la fourchette.",
    )
    return step, [join], [], precision


def main(folder: Path, downloads: Path = DOWNLOADS) -> None:
    files = {"A": downloads / "emp_2019.zip", "C": downloads / "RP2023_logemt.parquet"}
    sources, warnings = {name: SOURCES[name] for name in "ABCDE"}, []
    for name, path in files.items():
        known = sources[name]
        print(f"Reading {known.title}", flush=True)
        found = download(str(known.file), path)
        if found.sha256 != known.sha256:
            warnings.append(
                Text(
                    f"File {name} changed since {known.downloaded}: the results may differ.",
                    f"Le fichier {name} a changé depuis le {known.downloaded} : les résultats peuvent "
                    "différer.",
                )
            )
        sources[name] = replace(known, sha256=found.sha256, downloaded=found.downloaded)
    built = build(files["A"], files["C"])
    recipe = recipe_of(built.table, built.steps, list(sources.values()), warnings)
    with_the_voucher(
        folder,
        recipe,
        shared_variants(built.table, recipe.checks, built.households, built.homes, KEYS),
        partial(draw_tax_income, built.table, SEED),
        about_the_voucher,
    )
    # The national shares that fr_types_2019.py starts from: this is how its table was made.
    pa_csv.write_csv(built.national_shares, folder / "census_2023.csv")
    shutil.copytree(Path(__file__).parent / ID / "decisions", folder / "decisions", dirs_exist_ok=True)
    print(f"{built.table.num_rows} lines written to {folder}")


def _with_capped_keys(table: pa.Table) -> pa.Table:
    capped = table.append_column(_CARS, pc.min_element_wise(table["cars"], 2))
    return capped.append_column(_PERSONS, pc.min_element_wise(table["persons"], 5))


def _count(table: pa.Table, by: list[str]) -> pa.Table:
    """Add up ``count`` and ``rows`` by group, in the order of the groups."""
    counted = table.group_by(by, use_threads=False).aggregate([("count", "sum"), ("rows", "sum")])
    return counted.rename_columns([*by, "count", "rows"]).sort_by([(name, "ascending") for name in by])


def _read(archive: zipfile.ZipFile, name: str, delimiter: str, columns: str) -> pa.Table:
    """Read some columns of a file of the archive as text."""
    names = columns.split()
    with archive.open(name) as file:
        return pa_csv.read_csv(
            file,
            read_options=pa_csv.ReadOptions(encoding="latin-1"),
            parse_options=pa_csv.ParseOptions(delimiter=delimiter),
            convert_options=pa_csv.ConvertOptions(
                include_columns=names, column_types=dict.fromkeys(names, pa.string())
            ),
        )


def _text(column: pa.ChunkedArray) -> np.ndarray:
    return np.array(column.to_pylist())


def _numbers(column: pa.ChunkedArray) -> np.ndarray:
    """Return the numbers of a text column, NaN for the rest."""
    is_number = pc.match_substring_regex(column, r"^\d+(\.\d+)?$")
    return np.array(pc.cast(pc.if_else(is_number, column, None), pa.float64()), dtype=float)


def _recode(column: pa.ChunkedArray, names: Mapping[str, str], other: str | None = None) -> pa.ChunkedArray:
    """Replace each code by its name, and those not listed by ``other``."""
    position = pc.index_in(column, value_set=pa.array(list(names)))
    named = pc.take(pa.array(list(names.values())), position)
    if other is None and named.null_count:
        unknown = pc.unique(pc.filter(column, pc.is_null(named))).to_pylist()
        raise ValueError(f"codes {unknown} are not in the dictionary of the file: it may have changed")
    return named if other is None else pc.fill_null(named, other)


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit("Usage: fr_households_2019.py FOLDER [DOWNLOADS]")
    main(*map(Path, sys.argv[1:]))
