# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The table of a population, one row per household: its columns, their units, and what is refused.

``COLUMNS`` and ``TAX_HOUSEHOLD_COLUMNS`` are the only lists of units in the project. A file is never
corrected or converted: it is refused with the lines concerned, or read as it is with a warning.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pa_csv
import pyarrow.parquet as pq

from reformlab.data.weights import TAX_PARTS, unit_of, weighted_median
from reformlab.templates.energy_voucher import TAX_INCOME, TAX_UNITS
from reformlab.text import Refusal, Text


@dataclass(frozen=True)
class Column:
    """A column that the simulation reads."""

    name: str
    label: str
    unit: str
    rule: Literal["used once", "one of", "a number", "a whole number", "0 or more", "above 0", "1 or more"]
    required: bool = False
    energy: bool = False
    choices: tuple[str | int, ...] = ()  # for "one of"


COLUMNS = (
    Column("household_id", "Name or number of the household", "", "used once", required=True),
    Column("household_weight", "Weight of the row", "households", "above 0", required=True),
    Column("income", "Disposable income before the policy", "EUR per year", "a number", required=True),
    Column("consumption_units", "Consumption units of the household", "units", "above 0"),
    Column("energy_transport_fuel", "Petrol", "litres per year", "0 or more", energy=True),
    Column("energy_transport_diesel", "Diesel", "litres per year", "0 or more", energy=True),
    Column("energy_heating_fuel", "Heating oil", "litres per year", "0 or more", energy=True),
    Column("energy_natural_gas", "Natural gas", "m³ per year", "0 or more", energy=True),
    Column("carbon_emissions", "CO2 from all fuels, when they are not known", "tCO2 per year", "0 or more"),
    Column(TAX_INCOME, "Reference tax income of the tax household with the electricity contract",
           "EUR per year", "0 or more"),
    Column(TAX_UNITS, "Consumption units of this tax household: 1, then 0.5, then 0.3 per person", "units",
           "1 or more"),
)  # fmt: skip
# A table with ``tax_parts`` has one row per tax household: the persons on one tax declaration
TAX_HOUSEHOLD_COLUMNS = (
    Column("household_id", "Name or number of the tax household", "", "used once", required=True),
    Column("household_weight", "Weight of the row", "tax households", "above 0", required=True),
    Column("income", "Reference tax income, before the tax", "EUR per year", "0 or more", required=True),
    Column(TAX_PARTS, "Parts that divide the income (quotient familial)", "parts", "above 0", required=True),
    Column("situation", "Who declares: single, couple or widowed", "", "one of", required=True,
           choices=("single", "couple", "widowed")),
    Column("over_65", "Declarants aged over 65", "persons", "a whole number", required=True),
    Column("children", "Children under 18, not in shared custody", "persons", "a whole number",
           required=True),
    Column("shared_children", "Children under 18 in shared custody", "persons", "a whole number",
           required=True),
    Column("adult_children", "Adult children on the declaration", "persons", "a whole number", required=True),
    Column("half_part_box", "Box that gives a half part: L, P, S, T, W or none", "", "one of", required=True,
           choices=("none", "L", "P", "S", "T", "W")),
    Column("wages", "Wages declared by the couple or the person", "EUR per year", "0 or more", required=True),
    Column("pensions", "Pensions declared", "EUR per year", "0 or more", required=True),
    Column("flat_tax_income", "Capital income at the flat tax", "EUR per year", "0 or more", required=True),
    Column("gifts", "Gifts that reduce the tax by 66 % (box 7UF)", "EUR per year", "0 or more"),
    Column("care_home", "Cost of a care home (box 7CD)", "EUR per year", "0 or more"),
    Column("school_reduction", "Tax reduction for children at school", "EUR per year", "0 or more"),
    Column("overseas_reduction", "Tax reduction overseas: 0, 30 or 40", "%", "one of", choices=(0, 30, 40)),
)  # fmt: skip
EXTENSIONS = (".parquet", ".csv")

# Under this median, an income is probably monthly; above these litres, a quantity is probably in kWh
_LOWEST_MEDIAN_INCOME = 3_000
_MOST_LITRES = 20_000
_LINES_SHOWN = 5

_NUMBER_TYPES = (pa.types.is_integer, pa.types.is_floating, pa.types.is_decimal)
_NUMBER = r"^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$"
# A code such as 01 is not a number: read as one, it would lose its zero
_WHOLE_NUMBER = r"^-?(0|[1-9]\d*)$"
_PLAIN_NUMBER = r"^-?(0|[1-9]\d*)(\.\d+)?([eE][+-]?\d+)?$"


def columns_by_name(names: Collection[str]) -> dict[str, Column]:
    """Return the columns that a table with these names can have: those of its unit."""
    columns = TAX_HOUSEHOLD_COLUMNS if unit_of(names) == "tax_household" else COLUMNS
    return {column.name: column for column in columns}


class PopulationError(Exception):
    """A population that cannot be used, with words for the person who sent it."""

    def __init__(self, what: str, why: str, fix: str, status_code: int = 422) -> None:
        self.what = what
        self.why = why
        self.fix = fix
        self.status_code = status_code
        super().__init__(f"{what} — {why} — {fix}")

    def __reduce__(self) -> tuple[type[PopulationError], tuple[str, str, str, int]]:
        return type(self), (self.what, self.why, self.fix, self.status_code)


@dataclass(frozen=True)
class HouseholdTable:
    """The households of a file, and what may be wrong without being refused."""

    households: pa.Table
    warnings: tuple[str, ...]


def extension_of(file_name: str) -> str:
    """Return ``.csv`` or ``.parquet``, or refuse any other type of file."""
    extension = Path(file_name).suffix.lower()
    if extension not in EXTENSIONS:
        raise PopulationError(
            "This type of file cannot be read",
            f"Its name ends in '{extension}', and only .csv and .parquet files are read",
            "Save the table as CSV (UTF-8): spreadsheet programs offer it under 'Save as'",
        )
    return extension


def read_table(path: Path) -> HouseholdTable:
    """Read the households of a CSV or Parquet file, or refuse it.

    Raises:
        PopulationError: If the file cannot be read, or breaks the rule of a column.
    """
    is_csv = extension_of(path.name) == ".csv"
    if is_csv:
        _check_separator(path)
    try:
        table = _read_csv(path) if is_csv else pq.read_table(path)
    except (pa.ArrowException, OSError, UnicodeDecodeError) as exc:
        reason = "some letters are not in UTF-8" if "utf" in str(exc).lower() else str(exc).splitlines()[0]
        raise PopulationError(
            "The file cannot be read",
            f"{reason[0].upper()}{reason[1:]}",
            "Save the table again as CSV (UTF-8), with a comma between the columns and a point for decimals",
        ) from exc
    # A spreadsheet numbers its lines from 1, and the first one holds the names of the columns
    return check_table(table, _Lines("line", 2) if is_csv else _Lines("row", 1))


@dataclass(frozen=True)
class _Lines:
    """How to name rows to a person who opens the file."""

    word: str
    first: int

    def named(self, concerned: np.ndarray) -> str:
        numbers = np.flatnonzero(concerned) + self.first
        shown = [f"{number:,}" for number in numbers[:_LINES_SHOWN]]
        if len(numbers) > _LINES_SHOWN:
            shown.append(f"{len(numbers) - _LINES_SHOWN:,} more")
        return f"{self.word}{'s' if len(numbers) > 1 else ''} {in_words(shown)}"


def in_words(names: Sequence[str]) -> str:
    """Join names: ``a``, ``a and b``, ``a, b and c``."""
    return " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)


def _check_separator(path: Path) -> None:
    """Refuse a CSV file with other separators, before a decimal comma makes it unreadable."""
    with path.open(encoding="utf-8", errors="replace") as file:
        names = file.readline().strip()
    if "," not in names and any(mark in names for mark in ";\t|"):
        raise PopulationError(
            "The columns are not separated by commas",
            f"The first line is read as a single name: {names[:80]}",
            "Save the table with a comma between the columns, and a point for decimals",
        )


def _read_csv(path: Path) -> pa.Table:
    """Read every cell as text first: a cell that is not a number is then found, with its line."""
    with pa_csv.open_csv(path) as reader:
        names = reader.schema.names
    known = columns_by_name(names)
    text = pa_csv.ConvertOptions(column_types={name: pa.string() for name in names}, strings_can_be_null=True)
    table = pa_csv.read_csv(path, convert_options=text)
    columns = [
        column if name in known and _holds_numbers(known[name]) else _typed(column)
        for name, column in zip(table.column_names, table.columns, strict=True)
    ]
    return pa.table(columns, names=table.column_names)


def _holds_numbers(column: Column) -> bool:
    return column.rule != "used once" and not any(isinstance(choice, str) for choice in column.choices)


def _typed(text: pa.ChunkedArray) -> pa.ChunkedArray:
    """Return numbers when every cell is one, or else the text as it is."""
    if text.null_count < len(text):
        for pattern, kind in ((_WHOLE_NUMBER, pa.int64()), (_PLAIN_NUMBER, pa.float64())):
            if pc.all(pc.match_substring_regex(text, pattern)).as_py():
                try:
                    return text.cast(kind)
                except pa.ArrowInvalid:  # longer than the longest whole number
                    continue
    return text


def check_table(table: pa.Table, lines: _Lines = _Lines("row", 1)) -> HouseholdTable:
    """Return the households of a table that follows the rules of its columns, or refuse it."""
    names = table.column_names
    _check_names(names)
    if not table.num_rows:
        raise PopulationError(
            "The table has no household",
            "It has names of columns and nothing below",
            "Add one line per household",
        )
    _check_identifiers(table.column("household_id"), lines)
    known = columns_by_name(names)
    for i, name in enumerate(names):
        values, column = table.column(name), known.get(name)
        if column and _holds_numbers(column):
            table = table.set_column(i, name, _numbers(values, column, lines))
        elif column and column.choices:
            _check_choices(values.to_pylist(), column, lines)
        elif pa.types.is_floating(values.type):
            table = table.set_column(i, name, pc.if_else(pc.is_nan(values), None, values))
    if unit_of(names) == "tax_household":
        _check_declarants(table, lines)
    return HouseholdTable(table, tuple(_warnings(table, lines)))


def _check_names(names: list[str]) -> None:
    twice = sorted({name for name in names if names.count(name) > 1})
    if twice:
        raise PopulationError(
            "Two columns have the same name", f"The table has several {in_words(twice)}", "Keep one of each"
        )
    known = columns_by_name(names)
    missing = [column for column in known.values() if column.required and column.name not in names]
    if missing:
        needed = [f"{c.name} ({c.label.lower()}{f', in {c.unit}' if c.unit else ''})" for c in missing]
        ones = " Write 1 on every line if each line is one household."
        raise PopulationError(
            f"The table has no {in_words([column.name for column in missing])}",
            f"The simulation needs {in_words(needed)}. The columns of this file are {in_words(names)}",
            "Add what is missing, with exactly these names."
            + (ones if "household_weight" in [column.name for column in missing] else ""),
        )
    if unit_of(names) == "tax_household":
        return
    of_vouchers = [name for name in (TAX_INCOME, TAX_UNITS) if name in names]
    if len(of_vouchers) == 1:
        (given,), (other,) = of_vouchers, {TAX_INCOME, TAX_UNITS} - {*of_vouchers}
        raise Refusal(
            Text(f"The table has {given} without {other}", f"La table a {given} sans {other}"),
            Text(
                "The energy voucher depends on both: the tax income divided by the tax consumption units",
                "Le chèque énergie dépend des deux : le revenu fiscal divisé par les unités de consommation "
                "fiscales",
            ),
            Text(f"Add {other}, or remove {given}", f"Ajoutez {other}, ou retirez {given}"),
        )
    fuels = [column for column in COLUMNS if column.energy]
    if not of_vouchers and not {"carbon_emissions", *(column.name for column in fuels)} & {*names}:
        declared = [column.name for column in TAX_HOUSEHOLD_COLUMNS if column.name in names]
        if declared := [name for name in declared if name not in known]:
            raise PopulationError(
                f"The table has no {TAX_PARTS}",
                f"{in_words(declared)} {'are' if len(declared) > 1 else 'is'} in tables of tax households, "
                f"which need {TAX_PARTS}: the parts that divide the income (quotient familial)",
                f"Add {TAX_PARTS} to simulate the income tax. For a carbon tax, add the energy used instead, "
                "or carbon_emissions",
            )
        raise PopulationError(
            "The table says nothing about energy",
            "A carbon tax is computed from the energy that each household uses, and no column gives it",
            "Add at least one of these columns: "
            + ", ".join(f"{column.name} ({column.label.lower()}, {column.unit})" for column in fuels)
            + ". If you only know the emissions, add carbon_emissions (tCO2 per year). For an energy voucher "
            f"alone, add {TAX_INCOME} and {TAX_UNITS}",
        )


def _check_identifiers(identifiers: pa.ChunkedArray, lines: _Lines) -> None:
    empty = pc.is_null(identifiers, nan_is_null=True).to_numpy()
    if empty.any():
        raise PopulationError(
            "Some households have no household_id",
            f"The cell is empty on {lines.named(empty)}",
            "Give each household its own name or number",
        )
    if pa.types.is_dictionary(identifiers.type):
        identifiers = identifiers.cast(identifiers.type.value_type)
    codes = identifiers.combine_chunks().dictionary_encode().indices.to_numpy()
    repeated = np.bincount(codes)[codes] > 1
    if repeated.any():
        first = int(np.argmax(repeated))
        raise PopulationError(
            "Several lines have the same household_id",
            f"The table needs one line per household. Household {identifiers[first].as_py()} is on "
            f"{lines.named(codes == codes[first])}; in all, {int(repeated.sum()):,} lines share their "
            "household_id with another. This often means that the table has one line per person",
            "Bring the lines of each household together into one, with the sum of their incomes and energy",
        )


def _numbers(values: pa.ChunkedArray, column: Column, lines: _Lines) -> pa.ChunkedArray:
    """Return a column as numbers that follow its rule, or refuse it."""
    if pa.types.is_dictionary(values.type):
        values = values.cast(values.type.value_type)
    if pa.types.is_string(values.type) or pa.types.is_large_string(values.type):
        values = pc.utf8_trim_whitespace(values)
        written = pc.fill_null(pc.match_substring_regex(values, _NUMBER), True).to_numpy()
        numbers = pc.if_else(pa.array(written), values, None).cast(pa.float64())
    elif any(is_number(values.type) for is_number in _NUMBER_TYPES):
        numbers = values.cast(pa.float64(), safe=False)
        written = pc.fill_null(pc.invert(pc.is_inf(numbers)), True).to_numpy()
    else:
        written = np.zeros(len(values), dtype=bool)
        numbers = values
    if not written.all():
        example = values[int(np.argmin(written))].as_py()
        raise PopulationError(
            f"{column.name} has cells that are not numbers",
            f"For example '{example}', on {lines.named(~written)}",
            f"Write only numbers, in {column.unit}, with a point for decimals and no space or symbol: 1234.5",
        )
    empty = pc.is_null(numbers, nan_is_null=True).to_numpy()
    if empty.any():
        zero = " Write 0 only if the household uses none." if column.rule == "0 or more" else ""
        raise PopulationError(
            f"{column.name} has empty cells",
            f"The cell is empty on {lines.named(empty)}. An empty cell is not read as zero",
            f"Fill these cells, in {column.unit}, or remove these households.{zero}",
        )
    amounts = numbers.to_numpy()
    wrong = {
        "0 or more": amounts < 0,
        "above 0": amounts <= 0,
        "1 or more": amounts < 1,
        "a whole number": (amounts < 0) | (amounts % 1 != 0),
    }.get(column.rule)
    if wrong is not None and wrong.any():
        raise PopulationError(
            f"{column.name} must be {column.rule}",
            f"It is {amounts[np.argmax(wrong)]:g} on {lines.named(wrong)}",
            "Correct these cells, or remove these households",
        )
    if column.choices:
        _check_choices(amounts, column, lines)
    return numbers


def _check_choices(values: Sequence[Any] | np.ndarray, column: Column, lines: _Lines) -> None:
    """Refuse a cell that is not one of the words or numbers that the simulation knows."""
    wrong = np.array([value not in column.choices for value in values])
    if wrong.any():
        value = values[int(np.argmax(wrong))]
        raise PopulationError(
            f"{column.name} has an unknown value",
            f"It is {'empty' if value is None else f"'{value}'"} on {lines.named(wrong)}",
            f"Write one of these: {', '.join(map(str, column.choices))}",
        )


def _check_declarants(table: pa.Table, lines: _Lines) -> None:
    """Refuse more declarants over 65 than declarants."""
    over_65 = table["over_65"].to_numpy()
    wrong = over_65 > np.where(pc.equal(table["situation"], "couple").to_numpy(), 2, 1)
    if wrong.any():
        raise PopulationError(
            "over_65 counts more persons than those who declare",
            f"It is {over_65[np.argmax(wrong)]:g} on {lines.named(wrong)}. A couple has two declarants, and "
            "the others have one",
            "Count only the persons who declare, without the others who live with them",
        )


def _warnings(table: pa.Table, lines: _Lines) -> list[str]:
    """Return what may be a mistake. The numbers are used as they are."""
    found = []
    names = table.column_names
    fuels = [column for column in COLUMNS if column.energy]
    absent = [column for column in fuels if column.name not in names]
    if len(absent) < len(fuels):
        found += [
            f"The table has no {column.name}: {column.label.lower()} is counted as zero for every household."
            for column in absent
        ]
        if "carbon_emissions" in names:
            found.append("carbon_emissions is not used: the tax is computed from the energy columns.")
    incomes, weights = (table.column(name).to_numpy() for name in ("income", "household_weight"))
    median = weighted_median(incomes, weights)
    if median is not None and median < _LOWEST_MEDIAN_INCOME:
        found.append(
            f"Half of the households have {median:,.0f} EUR of income or less: "
            "it looks like a monthly income, and it is read as a yearly one."
        )
    for column in fuels:
        if column.name in names and column.unit.startswith("litres"):
            high = table.column(column.name).to_numpy() > _MOST_LITRES
            if high.any():
                found.append(
                    f"{column.name} is above {_MOST_LITRES:,} on {lines.named(high)}: "
                    "it looks like kWh, and it is read as litres per year."
                )
    return found
