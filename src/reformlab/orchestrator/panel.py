# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The results of a run: one row per household and year."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pa_csv
import pyarrow.parquet as pq

from reformlab.computation.result_normalizer import normalize_computation_result
from reformlab.data.weights import CONSUMPTION_UNITS, WEIGHT_COLUMN
from reformlab.orchestrator.runner import YearState
from reformlab.orchestrator.steps import COMPUTATION_RESULT_KEY
from reformlab.population.table import columns_by_name
from reformlab.templates.current_law import CURRENT_LAW_INCOME
from reformlab.templates.energy_voucher import ENTITLED

# A column of the population with more values than this makes groups that nobody can read.
MAX_VALUES = 50

# What a run computes or adds up, in the table of households, in the one of groups or in its effects.
_NAMES_OF_THE_RUN = {
    "year", "decile", "rows", "households", "winners", "losers", "revenue", "budget",
    "carbon_tax", "income_tax", "redistribution", "energy_voucher", ENTITLED, "entitled",
    "disposable_income", CURRENT_LAW_INCOME, "mean_income", "mean_effect", "total_effect", "spending",
}  # fmt: skip

# What the usual columns mean. Of another one, the screen can only show the name and the values.
_MEANINGS = {
    "tenure": "Owner or tenant",
    "cars": "Number of cars",
    "persons": "Number of persons in the household",
    "age_band": "Age of the main person",
    "dwelling": "House or flat",
    "heating": "Fuel of the heating",
    "surface_band": "Floor area of the home",
    "commune_density": "How dense the municipality is",
    "main_car_energy": "Fuel of the main car",
    "main_car_acquired": "Year when the main car was bought",
    "income_decile": "Tenth of households in the source of the data",
    "region": "Region",
    "region_code": "Region",
    "department": "Department",
    "situation": "Single person, couple or widowed person",
    "children": "Number of children under 18",
    "adult_children": "Number of adult children on the tax declaration",
    "over_65": "Number of declarants aged over 65",
    "overseas_reduction": "Lives overseas: 30 or 40 % off the tax",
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
        while shown in taken or (shown != name and shown in population.column_names):
            shown = f"population_{shown}"
        kept[shown] = name
    return kept


def _quantities(population: pa.Table) -> set[str]:
    """Return the identifiers and quantities of the calculation, which say nothing of a kind of household."""
    known = columns_by_name(population.column_names).values()
    return {c.name for c in known if c.rule != "one of" and c.unit not in ("persons", "%")}


def why_not_a_kind(population: pa.Table, column: str) -> str:
    """Say why a column that is not a name of ``kinds_of_household`` cannot group the results."""
    if column not in population.column_names:
        return "The population has no such column"
    if column in _quantities(population):
        return "It is an amount or an identifier, not a kind of household"
    for shown, name in kinds_of_household(population).items():
        if name == column:
            return f"The run has its own '{name}': the one of the population is '{shown}' in the results"
    return f"It has {_different_values(population[column]):,} different values: groups take 1 to {MAX_VALUES}"


def meaning(column: str) -> str:
    """Say in words what a column of the population is, or nothing when it is not a usual one."""
    return _MEANINGS.get(column, "")


def values_of(column: pa.ChunkedArray) -> list[Any]:
    """Return the different values of a column, in order. The last one is None when some are empty."""
    values = pc.unique(_plain(column))
    return sorted(values.drop_null().to_pylist()) + [None] * values.null_count


def _plain(column: pa.ChunkedArray) -> pa.ChunkedArray:
    """Return the values themselves, with one way only to be empty."""
    if pa.types.is_dictionary(column.type):
        return column.cast(column.type.value_type)
    if pa.types.is_floating(column.type):
        return pc.if_else(pc.is_nan(column), pa.scalar(None, column.type), column)
    return column


def _different_values(column: pa.ChunkedArray) -> int:
    """Count the values of a column, 0 when they cannot be compared, as lists."""
    try:
        return int(pc.count_distinct(_plain(column)).as_py())
    except pa.ArrowNotImplementedError:
        return 0


def describe_households(panel: pa.Table, population: pa.Table) -> tuple[pa.Table, list[str]]:
    """Add to the results what the population says of each household, and say which columns were renamed.

    Added: the weight, the consumption units and the columns of ``kinds_of_household``. Results that
    do not follow the households of the population, year after year, come back unchanged.
    """
    years = panel.num_rows // population.num_rows if population.num_rows else 0
    given = {name: _every_year(population[name], years) for name in population.column_names}
    if "household_id" not in given or not given["household_id"].equals(panel["household_id"]):
        return panel, []

    for name in (WEIGHT_COLUMN, CONSUMPTION_UNITS):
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
            renamed.append(
                f"The run has its own '{name}': the column of that name in the population is '{shown}' "
                "in the results"
            )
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
