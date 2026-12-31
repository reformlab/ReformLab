# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The results of a run: one row per household and year."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pa_csv
import pyarrow.parquet as pq

from reformlab.computation.result_normalizer import normalize_computation_result
from reformlab.data.weights import CONSUMPTION_UNITS, WEIGHT_COLUMN
from reformlab.orchestrator.runner import YearState
from reformlab.orchestrator.steps import COMPUTATION_RESULT_KEY
from reformlab.population.table import PERSONS, columns_by_name
from reformlab.templates.current_law import CURRENT_LAW_INCOME, UNCHANGED_INCOME, given_by_law
from reformlab.templates.energy_voucher import ENTITLED, TAX_INCOME, TAX_UNITS
from reformlab.templates.household_policies import POLICIES
from reformlab.templates.purchase_aid import AID_RECEIVED
from reformlab.text import Text, number

# A column of the population with more values than this makes groups that nobody can read.
MAX_VALUES = 50

# What a run computes or adds up, in the table of households, in the one of groups or in its views.
_NAMES_OF_THE_RUN = {
    "year", "decile", "rows", "households", "winners", "losers", "gains", "losses",
    ENTITLED, "entitled", "disposable_income", CURRENT_LAW_INCOME, UNCHANGED_INCOME, "mean_effect_unchanged",
    "mean_reaction", "mean_income", "mean_effect", "mean_gain", "mean_loss", "revenue", "spending", "budget",
    "share_of_income", "unchanged", "effect", "sorted_by", "band", "from", "to", "share",
    *(one.collects for one in POLICIES.values() if one.collects),
    *(one.gives.column for one in POLICIES.values() if one.gives), *(f"paid_{type_}" for type_ in POLICIES),
    *(given_by_law(type_) for type_ in POLICIES),
    *(name for names in AID_RECEIVED.values() for name in names),
}  # fmt: skip

# What each household can expect to own on 1 January, for each thing that the decisions follow: 0.1 electric
# cars out of 2, or a chance of 0.03 to be heated with a heat pump.
_OWN = "own_"


def own_columns(thing: str) -> tuple[str, str, str]:
    """Return the columns about a thing: how many of them with the policies, then under today's law.

    And out of how many, a column that is only there when this is not one for each household.
    """
    return f"{_OWN}{thing}", f"{_OWN}{thing}_by_law", f"{_OWN}{thing}_out_of"


def things_owned(columns: Collection[str]) -> list[str]:
    """Return the things that the results follow, in the order of the columns."""
    things = [name.removeprefix(_OWN) for name in columns if name.startswith(_OWN)]
    return [thing for thing in things if own_columns(thing)[1] in columns]


# What the usual columns mean. Of another one, the screen can only show the name.
_MEANINGS = {
    "family": Text("Kind of family", "Type de famille"),
    "tenure": Text("Owner or tenant", "Propriétaire ou locataire"),
    "tenure_in_detail": Text("Owner or kind of tenant", "Propriétaire ou type de locataire"),
    "municipality": Text("Town, or village and small town", "Ville, ou village et petite ville"),
    "occupation": Text("Occupation of the main person", "Métier de la personne de référence"),
    "cars": Text("Number of cars", "Nombre de voitures"),
    "persons": Text("Number of persons in the household", "Nombre de personnes du ménage"),
    "age_band": Text("Age of the main person", "Âge de la personne de référence"),
    "dwelling": Text("House or flat", "Maison ou appartement"),
    "heating": Text("Fuel of the heating", "Énergie de chauffage"),
    "surface_band": Text("Floor area of the home", "Surface du logement"),
    "built": Text("When the home was built", "Période de construction du logement"),
    "energy_label": Text("Energy label of the home", "Étiquette énergie du logement"),
    "parking": Text("Home with a parking place", "Logement avec une place de stationnement"),
    "main_car_energy": Text("Fuel of the main car", "Énergie de la voiture principale"),
    "main_car_acquired": Text("Year when the main car was bought", "Année d'achat de la voiture principale"),
    "income_decile": Text("Tenth given by the source of the data", "Dixième donné par la source des données"),
    "region": Text("Region", "Région"),
    "region_code": Text("Region", "Région"),
    "department": Text("Department", "Département"),
    "situation": Text(
        "Single person, couple or widowed person",
        "Personne seule, couple marié ou pacsé, ou personne veuve",
    ),
    "children": Text("Number of children under 18", "Nombre d'enfants de moins de 18 ans"),
    "dependent_children": Text(
        "Children aged 20 or less who live with their parents",
        "Enfants de 20 ans ou moins qui vivent chez leurs parents",
    ),
    "shared_children": Text(
        "Number of children under 18 in shared custody",
        "Nombre d'enfants de moins de 18 ans en résidence alternée",
    ),
    "adult_children": Text(
        "Number of adult children on the tax declaration",
        "Nombre d'enfants majeurs sur la déclaration de revenus",
    ),
    "over_65": Text("Number of declarants aged over 65", "Nombre de déclarants de plus de 65 ans"),
    "half_part_box": Text(
        "Box of the tax declaration that gives a half part",
        "Case de la déclaration de revenus qui donne une demi-part",
    ),
    "overseas_reduction": Text(
        "Lives overseas: 30 or 40% off the tax", "Réside outre-mer : 30 ou 40 % d'impôt en moins"
    ),
}

# Written on a column of the results that describes households, and is not an amount of the simulation.
_KIND = {"reformlab": "kind of household"}


def is_kind(field: pa.Field) -> bool:
    """Say whether a column of the results describes households: a text always does, a number if marked."""
    marked = (field.metadata or {}).get(b"reformlab") == b"kind of household"
    return marked or not (pa.types.is_floating(field.type) or pa.types.is_integer(field.type))


def kind_field(name: str, type_: pa.DataType) -> pa.Field:
    """Return the field of a column that describes households."""
    return pa.field(name, type_, metadata=_KIND)


def kinds_of_household(population: pa.Table, taken: Collection[str] = ()) -> dict[str, str]:
    """Return the columns of a population that a run keeps to group its results, by their name there.

    They have at most 50 different values. One named like something that the run computes, or like
    the names ``taken``, gets another name: it never replaces an amount.
    """
    taken = _NAMES_OF_THE_RUN.union(taken)
    quantities = _quantities(population)
    kept = {}
    for name in population.column_names:
        if name in quantities or not 0 < _different_values(population[name]) <= MAX_VALUES:
            continue
        shown = name
        while (
            shown in taken or shown.startswith(_OWN) or (shown != name and shown in population.column_names)
        ):
            shown = f"population_{shown}"
        kept[shown] = name
    return kept


def _quantities(population: pa.Table) -> set[str]:
    """Return the identifiers and quantities of the calculation, which say nothing of a kind of household."""
    known = columns_by_name(population.column_names).values()
    return {c.name for c in known if not c.choices and c.unit != PERSONS}


def why_not_a_kind(population: pa.Table, column: str) -> Text:
    """Say why a column that is not a name of ``kinds_of_household`` cannot group the results."""
    if column not in population.column_names:
        return Text("The population has no such column", "La population n'a pas cette colonne")
    if column in _quantities(population):
        return Text(
            "It is an amount or an identifier: it does not make groups",
            "C'est un montant ou un identifiant : il ne forme pas de groupes",
        )
    for shown, name in kinds_of_household(population).items():
        if name == column:
            return _renamed(name, shown)
    values = number(_different_values(population[column]))
    return Text(
        f"It has {values.en} different values: groups take 1 to {MAX_VALUES}",
        f"Elle a {values.fr} valeurs différentes : un regroupement en accepte de 1 à {MAX_VALUES}",
    )


def _renamed(name: str, shown: str) -> Text:
    return Text(
        f"The run has its own '{name}': the column of that name in the population is '{shown}' in the "
        "results",
        f"La simulation a sa propre colonne « {name} » : celle de la population s'appelle « {shown} » dans "
        "les résultats",
    )


def meaning(column: str) -> Text | None:
    """Say in words what a column of the population is, or nothing when it is not a usual one."""
    return _MEANINGS.get(column)


def called(column: str, recipe: Mapping[str, Any]) -> Text | None:
    """Return the words for a column: those of the author of the population, or the usual ones."""
    own = recipe.get("names", {}).get(column)
    return Text(**own) if own else meaning(column)


def values_of(column: pa.ChunkedArray) -> list[Any]:
    """Return the different values of a column, in order. The last one is None when some are empty."""
    values = pc.unique(_plain(column))
    return sorted(values.drop_null().to_pylist()) + [None] * values.null_count


_BYTES = (pa.types.is_binary, pa.types.is_large_binary, pa.types.is_fixed_size_binary)


def groups_of(column: pa.ChunkedArray) -> tuple[list[Any], np.ndarray]:
    """Return the different values of a column, in order, and the place among them of the one of each row."""
    values, plain = values_of(column), _plain(column)
    return values, pc.index_in(plain, pa.array(values, plain.type)).to_numpy()


def _plain(column: pa.ChunkedArray) -> pa.ChunkedArray:
    """Return the values themselves, with one way only to be empty. Bytes are read as words."""
    if pa.types.is_dictionary(column.type):  # categories of pandas, factors of R
        column = column.cast(column.type.value_type)
    if any(bytes_(column.type) for bytes_ in _BYTES):
        return column.cast(pa.string())
    if pa.types.is_floating(column.type):
        return pc.if_else(pc.is_nan(column), pa.scalar(None, column.type), column)
    return column


def _different_values(column: pa.ChunkedArray) -> int:
    """Count the values of a column, 0 when they cannot be compared, as lists or bytes that are no words."""
    try:
        return int(pc.count_distinct(_plain(column)).as_py())
    except (pa.ArrowNotImplementedError, pa.ArrowInvalid):
        return 0


def describe_households(panel: pa.Table, population: pa.Table) -> tuple[pa.Table, list[Text]]:
    """Add to the results what the population says of each household, and say which columns were renamed.

    Added: the weight, the consumption units, what decides an energy voucher when the results have one, and
    the columns of ``kinds_of_household``. Results that
    do not follow the households of the population, year after year, come back unchanged.
    """
    years = panel.num_rows // population.num_rows if population.num_rows else 0
    given = {name: _every_year(population[name], years) for name in population.column_names}
    if "household_id" not in given or not given["household_id"].equals(panel["household_id"]):
        return panel, []

    of_vouchers = (TAX_INCOME, TAX_UNITS) if ENTITLED in panel.column_names else ()
    for name in (WEIGHT_COLUMN, CONSUMPTION_UNITS, *of_vouchers):
        if name in given and name not in panel.column_names:
            panel = panel.append_column(name, given[name])
    # An engine may return the columns it received: they are not amounts that it computed.
    received = [name for name in panel.column_names if name in given and given[name].equals(panel[name])]
    renamed = []
    for shown, name in kinds_of_household(population, set(panel.column_names) - set(received)).items():
        column = _plain(population[name])
        if pa.types.is_string(column.type):  # a number takes little memory as it is
            column = column.dictionary_encode()
        values = _every_year(column, years)
        if shown in received:
            panel = panel.drop_columns([shown])
        panel = panel.append_column(kind_field(shown, values.type), values)
        if shown != name:
            renamed.append(_renamed(name, shown))
    return panel, renamed


def _every_year(column: pa.ChunkedArray, years: int) -> pa.ChunkedArray:
    """Repeat a column of the population for each year, without copying it."""
    return pa.chunked_array(column.chunks * years, column.type)


@dataclass(frozen=True)
class PanelOutput:
    """The table of results, with the columns ``household_id`` and ``year``."""

    table: pa.Table

    @classmethod
    def from_years(cls, states: Mapping[int, YearState]) -> PanelOutput:
        """Put the results of each year one under the other.

        Raises:
            NormalizationError: If the results have no column that the indicators can read.
        """
        tables = []
        for year, state in sorted(states.items()):
            table = normalize_computation_result(state.data[COMPUTATION_RESULT_KEY])
            if "household_id" not in table.column_names:  # OpenFisca returns no identifier
                table = table.append_column("household_id", pa.array(range(table.num_rows)))
            if "year" in table.column_names:
                table = table.drop_columns(["year"])
            tables.append(table.append_column("year", pa.array([year] * table.num_rows)))
        return cls(pa.concat_tables(tables, promote_options="permissive"))

    @property
    def schema(self) -> pa.Schema:
        return self.table.schema

    @property
    def shape(self) -> tuple[int, int]:
        return (self.table.num_rows, self.table.num_columns)

    def to_csv(self, path: str | Path) -> Path:
        pa_csv.write_csv(self.table, path)
        return Path(path)

    def to_parquet(self, path: str | Path, about: Mapping[str, str] | None = None) -> Path:
        """Write the table, and in the file what ``about`` says of it."""
        known = self.table.schema.metadata or {}
        added = {key.encode(): value.encode() for key, value in (about or {}).items()}
        # Amounts are nearly all different: listing their values first takes time and saves no space
        repeated = [field.name for field in self.table.schema if not pa.types.is_floating(field.type)]
        table = self.table.replace_schema_metadata({**known, **added})
        pq.write_table(table, path, use_dictionary=repeated)
        return Path(path)
