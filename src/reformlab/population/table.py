# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The table of a population, one row per household: its columns, their units, and what is refused.

``COLUMNS``, ``TAX_HOUSEHOLD_COLUMNS`` and ``FAMILY_COLUMNS`` are the only lists of units in the project. A
file is never corrected or converted: it is refused with the lines concerned, or read as it is with a warning.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pa_csv
import pyarrow.parquet as pq

from reformlab.data.weights import ROW_STANDS_FOR, TAX_PARTS, Unit, unit_of, weighted_median
from reformlab.templates.energy_voucher import TAX_INCOME, TAX_UNITS
from reformlab.text import Refusal, Text, listed, number

_USED_ONCE = Text("used once", "utilisé une seule fois")
_ONE_OF = Text("one of these values", "l'une de ces valeurs")
_A_NUMBER = Text("a number", "un nombre")
_A_WHOLE_NUMBER = Text("a whole number", "un nombre entier, 0 ou plus")
_ZERO_OR_MORE = Text("0 or more", "0 ou plus")
_ABOVE_ZERO = Text("above 0", "supérieur à 0")
_ONE_OR_MORE = Text("1 or more", "1 ou plus")
# Family benefits count children until 21: the complément familial does (social security code, R. 522-1)
_BIRTHS = (1998, 2019)
_A_BIRTH = Text(
    f"a year from {_BIRTHS[0]} to {_BIRTHS[1]}, or 0", f"une année de {_BIRTHS[0]} à {_BIRTHS[1]}, ou 0"
)


@dataclass(frozen=True)
class Column:
    """A column that the simulation reads. ``unit`` is None for an identifier."""

    name: str
    label: Text
    unit: Text | None
    rule: Text
    required: bool = False
    energy: bool = False
    choices: tuple[str | int, ...] = ()  # for "one of these values": the label gives them
    of_one_child: bool = False

    @property
    def example(self) -> str:
        """Return a whole number that this column can hold, or nothing if it also holds decimals."""
        if self.choices:
            return str(self.choices[0])
        return {_A_BIRTH: "2010", _A_WHOLE_NUMBER: "2"}.get(self.rule, "")

    @property
    def groups(self) -> bool:
        """Whether its values make groups of rows. A child has a number, which says nothing of its family."""
        return not self.of_one_child and (bool(self.choices) or self.unit == PERSONS)


PERSONS = Text("persons", "personnes")
_EUROS = Text("EUR per year", "€ par an")
_LITRES = Text("litres per year", "litres par an")
COLUMNS = (
    Column(
        "household_id",
        Text("Name or number of the household", "Nom ou numéro du ménage"),
        None,
        _USED_ONCE,
        required=True,
    ),
    Column(
        "household_weight",
        Text("Weight of the row", "Poids de la ligne"),
        ROW_STANDS_FOR["household"][1],
        _ABOVE_ZERO,
        required=True,
    ),
    Column(
        "income",
        Text("Disposable income before the policy", "Revenu disponible avant la politique"),
        _EUROS,
        _A_NUMBER,
        required=True,
    ),
    Column(
        "consumption_units",
        Text("Consumption units of the household", "Unités de consommation du ménage"),
        Text("units", "unités"),
        _ABOVE_ZERO,
    ),
    Column("energy_transport_fuel", Text("Petrol", "Essence"), _LITRES, _ZERO_OR_MORE, energy=True),
    Column("energy_transport_diesel", Text("Diesel", "Gazole"), _LITRES, _ZERO_OR_MORE, energy=True),
    Column(
        "energy_heating_fuel", Text("Heating oil", "Fioul domestique"), _LITRES, _ZERO_OR_MORE, energy=True
    ),
    Column(
        "energy_natural_gas",
        Text("Natural gas", "Gaz naturel"),
        Text("m³ per year", "m³ par an"),
        _ZERO_OR_MORE,
        energy=True,
    ),
    Column(
        "carbon_emissions",
        Text(
            "CO2 from all fuels, when they are not known",
            "CO2 de toutes les énergies, quand on ne les connaît pas une par une",
        ),
        Text("tCO2 per year", "tCO2 par an"),
        _ZERO_OR_MORE,
    ),
    Column(
        TAX_INCOME,
        Text(
            "Reference tax income of the tax household with the electricity contract",
            "Revenu fiscal de référence du foyer fiscal qui a le contrat d'électricité",
        ),
        _EUROS,
        _ZERO_OR_MORE,
    ),
    Column(
        TAX_UNITS,
        Text(
            "Consumption units of this tax household: 1 for the first person, 0.5 for the second, 0.3 for "
            "each other one",
            "Unités de consommation de ce foyer fiscal : 1 pour la première personne, 0,5 pour la deuxième, "
            "0,3 pour chacune des autres",
        ),
        Text("units", "unités"),
        _ONE_OR_MORE,
    ),
)
# A table with ``tax_parts`` has one row per tax household: the persons on one tax declaration
TAX_HOUSEHOLD_COLUMNS = (
    Column("household_id", Text("Name or number of the tax household", "Nom ou numéro du foyer fiscal"),
           None, _USED_ONCE, required=True),
    Column("household_weight", Text("Weight of the row", "Poids de la ligne"),
           ROW_STANDS_FOR["tax_household"][1], _ABOVE_ZERO, required=True),
    Column("income", Text("Reference tax income, before the tax",
                          "Revenu fiscal de référence, avant l'impôt"),
           _EUROS, _ZERO_OR_MORE, required=True),
    Column(TAX_PARTS, Text("Parts that divide the income (quotient familial)",
                           "Parts qui divisent le revenu (quotient familial)"),
           Text("parts", "parts"), _ABOVE_ZERO, required=True),
    Column("situation", Text("Who declares: single, couple or widowed",
                             "Qui déclare : personne seule (single), couple marié ou pacsé (couple) ou "
                             "personne veuve (widowed)"),
           None, _ONE_OF, required=True, choices=("single", "couple", "widowed")),
    Column("over_65", Text("Declarants aged over 65", "Déclarants de plus de 65 ans"),
           PERSONS, _A_WHOLE_NUMBER, required=True),
    Column("children", Text("Children under 18, not in shared custody",
                            "Enfants de moins de 18 ans, hors résidence alternée"),
           PERSONS, _A_WHOLE_NUMBER, required=True),
    Column("shared_children", Text("Children under 18 in shared custody",
                                   "Enfants de moins de 18 ans en résidence alternée"),
           PERSONS, _A_WHOLE_NUMBER, required=True),
    Column("adult_children", Text("Adult children on the declaration",
                                  "Enfants majeurs rattachés à la déclaration"),
           PERSONS, _A_WHOLE_NUMBER, required=True),
    Column("half_part_box", Text("Box that gives a half part: L, P, S, T, W or none",
                                 "Case qui donne une demi-part : L, P, S, T, W ou aucune (none)"),
           None, _ONE_OF, required=True, choices=("none", "L", "P", "S", "T", "W")),
    Column("wages", Text("Wages declared by the couple or the person",
                         "Salaires déclarés par le couple ou la personne"),
           _EUROS, _ZERO_OR_MORE, required=True),
    Column("pensions", Text("Pensions declared", "Pensions déclarées"),
           _EUROS, _ZERO_OR_MORE, required=True),
    Column("flat_tax_income", Text("Capital income at the flat tax",
                                   "Revenus du capital au prélèvement forfaitaire unique"),
           _EUROS, _ZERO_OR_MORE, required=True),
    Column("gifts", Text("Gifts that reduce the tax by 66% (box 7UF)",
                         "Dons qui donnent droit à une réduction d'impôt de 66 % (case 7UF)"),
           _EUROS, _ZERO_OR_MORE),
    Column("care_home", Text("Cost of a care home (box 7CD)",
                             "Dépenses d'accueil dans un établissement pour personnes dépendantes (case "
                             "7CD)"),
           _EUROS, _ZERO_OR_MORE),
    Column("school_reduction", Text("Tax reduction for children who study",
                                    "Réduction d'impôt pour les enfants qui poursuivent leurs études"),
           _EUROS, _ZERO_OR_MORE),
    Column("overseas_reduction", Text("Tax reduction overseas: 0, 30 or 40",
                                      "Réduction d'impôt outre-mer : 0, 30 ou 40"),
           Text.same("%"), _ONE_OF, choices=(0, 30, 40)),
)  # fmt: skip
MOST_CHILDREN = 6
FAMILY_TYPES = ("married or PACS", "unmarried couple", "one parent")
_YEAR, _MONTH = Text("year", "année"), Text("month, from 1 to 12", "mois, de 1 à 12")
# A table with ``born_1`` has one row per family with children: two parents or one, and up to six children
FAMILY_COLUMNS = (
    Column("household_id", Text("Name or number of the family", "Nom ou numéro de la famille"),
           None, _USED_ONCE, required=True),
    Column("household_weight", Text("Weight of the row", "Poids de la ligne"),
           ROW_STANDS_FOR["family"][1], _ABOVE_ZERO, required=True),
    Column("income", Text("Disposable income before the policy", "Revenu disponible avant la politique"),
           _EUROS, _ZERO_OR_MORE, required=True),
    Column("consumption_units", Text("Consumption units of the family",
                                     "Unités de consommation de la famille"),
           Text("units", "unités"), _ONE_OR_MORE, required=True),
    Column("income_2017", Text("Income declared by the parents for 2017: the benefits of 2019 depend on it",
                               "Revenu déclaré par les parents pour 2017 : les prestations de 2019 en "
                               "dépendent"),
           _EUROS, _ZERO_OR_MORE, required=True),
    Column("part_1", Text("Part of the income of the parents that parent 1 has, from 0 to 1",
                          "Part du revenu des parents qu'a le parent 1, de 0 à 1"),
           Text.same("0-1"), _ZERO_OR_MORE, required=True),
    Column("family_type", Text("Parents: married or PACS, unmarried couple, or one parent",
                               "Parents : mariés ou pacsés (married or PACS), couple ni marié ni pacsé "
                               "(unmarried couple) ou un seul parent (one parent)"),
           None, _ONE_OF, required=True, choices=FAMILY_TYPES),
    Column("age_1", Text("Age of parent 1, responsible for the file at the family benefits office",
                         "Âge du parent 1, responsable du dossier à la caisse d'allocations familiales"),
           Text("years", "ans"), _A_WHOLE_NUMBER, required=True),
    Column("age_2", Text("Age of parent 2, 0 without one", "Âge du parent 2, 0 s'il n'existe pas"),
           Text("years", "ans"), _A_WHOLE_NUMBER, required=True),
    Column("children", Text("Children under 21, six at most", "Enfants de moins de 21 ans, six au plus"),
           PERSONS, _A_WHOLE_NUMBER, required=True),
    *(
        column
        for child in range(1, MOST_CHILDREN + 1)
        for column in (
            Column(f"born_{child}", Text(f"Year of birth of child {child}, 0 without one",
                                         f"Année de naissance de l'enfant {child}, 0 s'il n'existe pas"),
                   _YEAR, _A_BIRTH, required=True),
            Column(f"month_{child}", Text(f"Month of birth of child {child}, 0 without one",
                                          f"Mois de naissance de l'enfant {child}, 0 s'il n'existe pas"),
                   _MONTH, _A_WHOLE_NUMBER, required=True),
            Column(f"child_work_{child}",
                   Text(f"Job of child {child}: 0 none, 1 with the right to family benefits, 2 paid too much "
                        "for it",
                        f"Emploi de l'enfant {child} : 0 aucun, 1 avec le droit aux prestations familiales, "
                        "2 trop payé pour l'avoir"),
                   None, _ONE_OF, required=True, choices=(0, 1, 2), of_one_child=True),
        )
    ),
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


def columns_for(unit: Unit) -> tuple[Column, ...]:
    """Return the columns that a table can have when each row stands for this unit."""
    return {"tax_household": TAX_HOUSEHOLD_COLUMNS, "family": FAMILY_COLUMNS, "household": COLUMNS}[unit]


def columns_by_name(names: Collection[str]) -> dict[str, Column]:
    """Return the columns that a table with these names can have: those of its unit."""
    return {column.name: column for column in columns_for(unit_of(names))}


class PopulationError(Refusal):
    """A population that cannot be used, with words for the person who sent it."""


@dataclass(frozen=True)
class HouseholdTable:
    """The households of a file, and what may be wrong without being refused."""

    households: pa.Table
    warnings: tuple[Text, ...]


def extension_of(file_name: str) -> str:
    """Return ``.csv`` or ``.parquet``, or refuse any other type of file."""
    extension = Path(file_name).suffix.lower()
    if extension not in EXTENSIONS:
        raise PopulationError(
            Text("This type of file cannot be read", "Ce type de fichier ne peut pas être lu"),
            Text(
                f"Its name ends in '{extension}', and only .csv and .parquet files are read",
                f"Son nom finit par « {extension} », et seuls les fichiers .csv et .parquet sont lus",
            ),
            Text(
                "Save the table as CSV (UTF-8): spreadsheet programs offer it under 'Save as'",
                "Enregistrez le tableau en CSV (UTF-8) : les tableurs le proposent dans « Enregistrer sous »",
            ),
        )
    return extension


def read_table(path: Path) -> HouseholdTable:
    """Read the households of a CSV or Parquet file, or refuse it.

    Raises:
        PopulationError: If the file cannot be read, or breaks the rule of a column.
    """
    is_csv = extension_of(path.name) == ".csv"
    table = _read(path, _read_csv if is_csv else pq.read_table)
    return check_table(table, IN_A_CSV if is_csv else Lines(_ROW, 1))


def read_cells(path: Path) -> pa.Table:
    """Read a CSV or Parquet file of any columns, or refuse it. A code such as 01 stays text."""
    is_csv = extension_of(path.name) == ".csv"
    return _read(path, _read_any_csv if is_csv else pq.read_table)


def _read(path: Path, reader: Callable[[Path], pa.Table]) -> pa.Table:
    try:
        return reader(path)
    except (pa.ArrowException, OSError, UnicodeDecodeError) as exc:
        reason = str(exc).splitlines()[0]
        raise PopulationError(
            Text("The file cannot be read", "Le fichier ne peut pas être lu"),
            Text("Some letters are not in UTF-8", "Certaines lettres ne sont pas en UTF-8")
            if "utf" in reason.lower()
            else Text.same(f"{reason[0].upper()}{reason[1:]}"),
            Text(
                "Save the table again as CSV (UTF-8), with a comma between the columns and a point for "
                "decimals",
                "Enregistrez de nouveau le tableau en CSV (UTF-8), avec une virgule entre les colonnes et un "
                "point pour les décimales",
            ),
        ) from exc


@dataclass(frozen=True)
class Lines:
    """How to name rows to a person who opens the file."""

    word: Text
    first: int

    def named(self, concerned: np.ndarray) -> Text:
        """Return "line 5", or "lines 5, 8 and 3 more"."""
        numbers = np.flatnonzero(concerned) + self.first
        shown = [number(one) for one in numbers[:_LINES_SHOWN]]
        if len(numbers) > _LINES_SHOWN:
            more = number(len(numbers) - _LINES_SHOWN)
            shown.append(Text(f"{more.en} more", f"{more.fr} autres"))
        some, s = listed(shown), "s" if len(numbers) > 1 else ""
        return Text(f"{self.word.en}{s} {some.en}", f"{self.word.fr}{s} {some.fr}")


def column_names(path: Path) -> list[str]:
    """Return the names of the columns of a table, without reading its rows."""
    if extension_of(path.name) == ".parquet":
        return list(pq.read_schema(path).names)
    with pa_csv.open_csv(path) as reader:
        return list(reader.schema.names)


def _check_separator(path: Path) -> None:
    """Refuse a CSV file with other separators, before a decimal comma makes it unreadable."""
    with path.open(encoding="utf-8", errors="replace") as file:
        names = file.readline().strip()
    if "," not in names and any(mark in names for mark in ";\t|"):
        raise PopulationError(
            Text(
                "The columns are not separated by commas",
                "Les colonnes ne sont pas séparées par des virgules",
            ),
            Text(
                f"The first line is read as a single name: {names[:80]}",
                f"La première ligne est lue comme un seul nom : {names[:80]}",
            ),
            Text(
                "Save the table with a comma between the columns, and a point for decimals",
                "Enregistrez le tableau avec une virgule entre les colonnes, et un point pour les décimales",
            ),
        )


def _read_csv(path: Path) -> pa.Table:
    """Read a table of households. A usual column stays text: a cell that is not a number is then found."""
    table = _read_text(path)
    known = columns_by_name(table.column_names)
    columns = [
        column if name in known and _holds_numbers(known[name]) else _typed(column)
        for name, column in zip(table.column_names, table.columns, strict=True)
    ]
    return pa.table(columns, names=table.column_names)


def _read_any_csv(path: Path) -> pa.Table:
    table = _read_text(path)
    return pa.table([_typed(column) for column in table.columns], names=table.column_names)


def _read_text(path: Path) -> pa.Table:
    """Read every cell as text, and an empty one as nothing."""
    _check_separator(path)
    with pa_csv.open_csv(path) as reader:
        names = reader.schema.names
    text = pa_csv.ConvertOptions(column_types={name: pa.string() for name in names}, strings_can_be_null=True)
    return pa_csv.read_csv(path, convert_options=text)


def _holds_numbers(column: Column) -> bool:
    return column.rule != _USED_ONCE and not any(isinstance(choice, str) for choice in column.choices)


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


NOTHING_BELOW = Text(
    "It has names of columns and nothing below", "Il a des noms de colonnes et rien en dessous"
)
_ROW = Text("row", "rangée")
IN_A_CSV = Lines(Text("line", "ligne"), 2)  # a spreadsheet numbers lines from 1, and names come first


def check_table(table: pa.Table, lines: Lines = Lines(_ROW, 1)) -> HouseholdTable:
    """Return the households of a table that follows the rules of its columns, or refuse it."""
    names = table.column_names
    one, _ = ROW_STANDS_FOR[unit_of(names)]
    _check_names(names)
    if not table.num_rows:
        raise PopulationError(
            Text(f"The table has no {one.en}", f"Le tableau n'a pas de {one.fr}"),
            NOTHING_BELOW,
            Text(f"Add one line per {one.en}", f"Ajoutez une ligne par {one.fr}"),
        )
    _check_identifiers(table.column("household_id"), one, lines)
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
    if unit_of(names) == "family":
        _check_family(table, lines)
    return HouseholdTable(table, tuple(_warnings(table, lines)))


def _check_names(names: list[str]) -> None:
    twice = sorted({name for name in names if names.count(name) > 1})
    if twice:
        several = listed(twice)
        raise PopulationError(
            Text("Two columns have the same name", "Deux colonnes ont le même nom"),
            Text(f"The table has several {several.en}", f"Le tableau a plusieurs colonnes {several.fr}"),
            Text("Keep one of each", "Gardez-en une seule de chaque nom"),
        )
    known = columns_by_name(names)
    missing = [column for column in known.values() if column.required and column.name not in names]
    if missing:
        absent, needed, found = (
            listed(some) for some in ([c.name for c in missing], [_described(c) for c in missing], names)
        )
        no_weight = "household_weight" in [column.name for column in missing]
        one, _ = ROW_STANDS_FOR[unit_of(names)]
        raise PopulationError(
            Text(f"The table has no {absent.en}", f"Il manque au tableau {absent.fr}"),
            Text(
                f"The simulation needs {needed.en}. The columns of this file are {found.en}",
                f"La simulation a besoin de {needed.fr}. Les colonnes de ce fichier sont {found.fr}",
            ),
            Text(
                "Add what is missing, with exactly these names."
                + (f" Write 1 on every line if each line is one {one.en}." if no_weight else ""),
                "Ajoutez ce qui manque, avec exactement ces noms."
                + (f" Écrivez 1 à chaque ligne si chaque ligne compte pour 1 {one.fr}." if no_weight else ""),
            ),
        )
    if unit_of(names) != "household":
        return
    of_vouchers = [name for name in (TAX_INCOME, TAX_UNITS) if name in names]
    if len(of_vouchers) == 1:
        (given,), (other,) = of_vouchers, {TAX_INCOME, TAX_UNITS} - {*of_vouchers}
        raise PopulationError(
            Text(f"The table has {given} without {other}", f"Le tableau a {given} sans {other}"),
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
            several, are = listed(declared), len(declared) > 1
            raise PopulationError(
                Text(f"The table has no {TAX_PARTS}", f"Il manque au tableau {TAX_PARTS}"),
                Text(
                    f"{several.en} {'are' if are else 'is'} in tables of tax households, which need "
                    f"{TAX_PARTS}: the parts that divide the income (quotient familial)",
                    f"{several.fr} {'sont des colonnes' if are else 'est une colonne'} des tableaux de "
                    f"foyers fiscaux, qui ont besoin de {TAX_PARTS} : les parts qui divisent le revenu "
                    "(quotient familial)",
                ),
                Text(
                    f"Add {TAX_PARTS} to simulate the income tax. For a carbon tax, add the energy used "
                    "instead, or carbon_emissions",
                    f"Ajoutez {TAX_PARTS} pour simuler l'impôt sur le revenu. Pour une taxe carbone, ajoutez "
                    "plutôt les énergies consommées, ou carbon_emissions",
                ),
            )
        columns = [_described(column) for column in fuels]
        raise PopulationError(
            Text("The table says nothing about energy", "Le tableau ne dit rien de l'énergie"),
            Text(
                "A carbon tax is computed from the energy that each household uses, and no column gives it",
                "Une taxe carbone se calcule à partir de l'énergie que chaque ménage consomme, et aucune "
                "colonne ne la donne",
            ),
            Text(
                f"Add at least one of these columns: {', '.join(column.en for column in columns)}. "
                "If you only know the emissions, add carbon_emissions (tCO2 per year). For an energy "
                f"voucher alone, add {TAX_INCOME} and {TAX_UNITS}",
                f"Ajoutez au moins une de ces colonnes : {', '.join(column.fr for column in columns)}. "
                "Si vous ne connaissez que les émissions, ajoutez carbon_emissions (tCO2 par an). Pour un "
                f"chèque énergie seul, ajoutez {TAX_INCOME} et {TAX_UNITS}",
            ),
        )


def _described(column: Column) -> Text:
    """Return the name of a column with its meaning and its unit, to ask for it."""
    unit = column.unit or Text.same("")
    return Text(
        f"{column.name} ({column.label.en.lower()}{unit.en and f', in {unit.en}'})",
        f"{column.name} ({column.label.fr.lower()}{unit.fr and f', en {unit.fr}'})",
    )


def _check_identifiers(identifiers: pa.ChunkedArray, one: Text, lines: Lines) -> None:
    empty = pc.is_null(identifiers, nan_is_null=True).to_numpy()
    if empty.any():
        where = lines.named(empty)
        raise PopulationError(
            Text("Some lines have no household_id", "Des lignes n'ont pas de household_id"),
            Text(f"The cell is empty on {where.en}", f"La cellule est vide : {where.fr}"),
            Text(
                f"Give each {one.en} its own name or number",
                f"Donnez à chaque {one.fr} son propre nom ou numéro",
            ),
        )
    if pa.types.is_dictionary(identifiers.type):
        identifiers = identifiers.cast(identifiers.type.value_type)
    codes = identifiers.combine_chunks().dictionary_encode().indices.to_numpy()
    repeated = np.bincount(codes)[codes] > 1
    if repeated.any():
        first = int(np.argmax(repeated))
        repeats, where = identifiers[first].as_py(), lines.named(codes == codes[first])
        shared = number(int(repeated.sum()))
        raise PopulationError(
            Text("Several lines have the same household_id", "Plusieurs lignes ont le même household_id"),
            Text(
                f"The table needs one line per {one.en}. '{repeats}' is on {where.en}; in all, "
                f"{shared.en} lines share their household_id with another. This often means that the table "
                "has one line per person",
                f"Il faut une ligne par {one.fr}. « {repeats} » occupe les {where.fr} ; en tout, "
                f"{shared.fr} lignes ont le même household_id qu'une autre. C'est souvent le signe d'un "
                "tableau avec une ligne par personne",
            ),
            Text(
                f"Bring the lines of each {one.en} together into one, with the sum of their amounts",
                f"Réunissez les lignes de chaque {one.fr} en une seule, avec la somme de leurs montants",
            ),
        )


def _numbers(values: pa.ChunkedArray, column: Column, lines: Lines) -> pa.ChunkedArray:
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
    unit = column.unit or Text.same("")
    if not written.all():
        example, where = values[int(np.argmin(written))].as_py(), lines.named(~written)
        raise PopulationError(
            Text(
                f"{column.name} has cells that are not numbers",
                f"{column.name} a des cellules qui ne sont pas des nombres",
            ),
            Text(f"For example '{example}', on {where.en}", f"Par exemple « {example} » : {where.fr}"),
            Text(
                f"Write only whole numbers, with no space, letter or symbol, such as {column.example}"
                f"{unit.en and f' ({unit.en})'}",
                f"N'écrivez que des nombres entiers, sans espace, lettre ni symbole, comme {column.example}"
                f"{unit.fr and f' ({unit.fr})'}",
            )
            if column.example
            else Text(
                f"Write only numbers, in {unit.en}, with a point for decimals and no space or symbol: 1234.5",
                f"N'écrivez que des nombres, en {unit.fr}, avec un point pour les décimales, sans espace ni "
                "symbole : 1234.5",
            ),
        )
    empty = pc.is_null(numbers, nan_is_null=True).to_numpy()
    if empty.any():
        where, can_be_zero = lines.named(empty), column.rule == _ZERO_OR_MORE
        raise PopulationError(
            Text(f"{column.name} has empty cells", f"{column.name} a des cellules vides"),
            Text(
                f"The cell is empty on {where.en}. An empty cell is not read as zero",
                f"La cellule est vide : {where.fr}. Une cellule vide n'est pas lue comme un zéro",
            ),
            Text(
                f"Fill these cells, in {unit.en}, or remove these lines."
                + (" Write 0 only if there is none." if can_be_zero else ""),
                f"Remplissez ces cellules, en {unit.fr}, ou retirez ces lignes."
                + (" N'écrivez 0 que s'il n'y en a pas." if can_be_zero else ""),
            ),
        )
    amounts = numbers.to_numpy()
    wrong = {
        _ZERO_OR_MORE: amounts < 0,
        _ABOVE_ZERO: amounts <= 0,
        _ONE_OR_MORE: amounts < 1,
        _A_WHOLE_NUMBER: (amounts < 0) | (amounts % 1 != 0),
        _A_BIRTH: (amounts != 0) & ~np.isin(amounts, np.arange(_BIRTHS[0], _BIRTHS[1] + 1)),
    }.get(column.rule)
    if wrong is not None and wrong.any():
        rule, amount, where = column.rule, number(amounts[np.argmax(wrong)], "g"), lines.named(wrong)
        raise PopulationError(
            Text(f"{column.name} must be {rule.en}", f"{column.name} doit être {rule.fr}"),
            Text(f"It is {amount.en} on {where.en}", f"La valeur est {amount.fr} : {where.fr}"),
            Text(
                "Write the year of birth, not the age. Leave out a child who was 21 before "
                f"{_BIRTHS[1]}, or who was born after it, and do not count this child in children",
                "Écrivez l'année de naissance, et non l'âge. Ne mettez pas un enfant qui avait 21 ans avant "
                f"{_BIRTHS[1]}, ou qui est né après, et ne le comptez pas dans children",
            )
            if column.rule == _A_BIRTH
            else Text(
                "Correct these cells, or remove these lines",
                "Corrigez ces cellules, ou retirez ces lignes",
            ),
        )
    if column.choices:
        _check_choices(amounts, column, lines)
    return numbers


def _check_choices(values: Sequence[Any] | np.ndarray, column: Column, lines: Lines) -> None:
    """Refuse a cell that is not one of the words or numbers that the simulation knows."""
    wrong = np.array([value not in column.choices for value in values])
    if wrong.any():
        value, where = values[int(np.argmax(wrong))], lines.named(wrong)
        choices = ", ".join(map(str, column.choices))
        raise PopulationError(
            Text(f"{column.name} has an unknown value", f"{column.name} a une valeur inconnue"),
            Text(f"It is empty on {where.en}", f"La cellule est vide : {where.fr}")
            if value is None
            else Text(f"It is '{value}' on {where.en}", f"La valeur est « {value} » : {where.fr}"),
            Text(f"Write one of these: {choices}", f"Écrivez l'une de ces valeurs : {choices}"),
        )


def _check_declarants(table: pa.Table, lines: Lines) -> None:
    """Refuse more declarants over 65 than declarants."""
    over_65 = table["over_65"].to_numpy()
    wrong = over_65 > np.where(pc.equal(table["situation"], "couple").to_numpy(), 2, 1)
    if wrong.any():
        most, where = f"{over_65[np.argmax(wrong)]:g}", lines.named(wrong)
        raise PopulationError(
            Text(
                "over_65 counts more persons than those who declare",
                "over_65 compte plus de personnes qu'il n'y a de déclarants",
            ),
            Text(
                f"It is {most} on {where.en}. A couple has two declarants, and the others have one",
                f"La valeur est {most} : {where.fr}. Un couple a deux déclarants, et les autres un seul",
            ),
            Text(
                "Count only the persons who declare, without the others who live with them",
                "Ne comptez que les déclarants, sans les autres personnes qui vivent avec eux",
            ),
        )


def _check_family(table: pa.Table, lines: Lines) -> None:
    """Refuse a family whose parents or children do not hold together."""
    column = {
        name: table[name].to_numpy(zero_copy_only=False)
        for name in (column.name for column in FAMILY_COLUMNS if column.name in table.column_names)
    }
    born, month, job = (
        np.stack([column[f"{what}_{child}"] for child in range(1, MOST_CHILDREN + 1)])
        for what in ("born", "month", "child_work")
    )
    number_of, place = column["children"], np.arange(1, MOST_CHILDREN + 1)[:, None]
    two = column["family_type"] != "one parent"
    broken = {
        ("children", "born_1"): ((born > 0) != (place <= number_of)).any(axis=0) | (number_of < 1),
        ("born_1", "month_1"): ((month < (born > 0)) | (month > 12 * (born > 0))).any(axis=0),
        ("born_1", "child_work_1"): ((job > 0) & (born == 0)).any(axis=0),
        ("family_type", "age_2"): two != (column["age_2"] > 0),
        ("family_type", "part_1"): (column["part_1"] > 1) | (~two & (column["part_1"] != 1)),
    }
    for (first, second), wrong in broken.items():
        if wrong.any():
            where = lines.named(wrong)
            raise PopulationError(
                Text(f"{first} and {second} contradict each other", f"{first} et {second} se contredisent"),
                Text(
                    f"They do on {where.en}. {_FAMILY_RULES[second].en}",
                    f"Lieu : {where.fr}. {_FAMILY_RULES[second].fr}",
                ),
                Text(
                    "Correct these cells, or remove these lines",
                    "Corrigez ces cellules, ou retirez ces lignes",
                ),
            )


_FAMILY_RULES = {
    "born_1": Text(
        "A family has 1 to 6 children, and a year of birth for each of them from born_1 on: 0 for the rest",
        "Une famille a de 1 à 6 enfants, et une année de naissance pour chacun à partir de born_1 : 0 pour "
        "le reste",
    ),
    "month_1": Text(
        "Each child has a month of birth, from 1 to 12: 0 without a child",
        "Chaque enfant a un mois de naissance, de 1 à 12 : 0 sans enfant",
    ),
    "child_work_1": Text(
        "child_work is 0 where there is no child",
        "child_work vaut 0 là où il n'y a pas d'enfant",
    ),
    "age_2": Text(
        "A couple has the age of parent 2, and one parent has 0",
        "Un couple a l'âge du parent 2, et un parent seul a 0",
    ),
    "part_1": Text(
        "part_1 goes from 0 to 1, and one parent has all: 1",
        "part_1 va de 0 à 1, et un parent seul a tout : 1",
    ),
}


def _warnings(table: pa.Table, lines: Lines) -> list[Text]:
    """Return what may be a mistake. The numbers are used as they are."""
    found = []
    names = table.column_names
    fuels = [column for column in COLUMNS if column.energy]
    absent = [column for column in fuels if column.name not in names]
    if len(absent) < len(fuels):
        found += [
            Text(
                f"The table has no {column.name}: {column.label.en.lower()} is counted as zero for every "
                "household.",
                f"Le tableau n'a pas de colonne {column.name} : la consommation ({column.label.fr.lower()}) "
                "est comptée à zéro pour chaque ménage.",
            )
            for column in absent
        ]
        if "carbon_emissions" in names:
            found.append(
                Text(
                    "carbon_emissions is not used: the tax is computed from the energy columns.",
                    "carbon_emissions n'est pas utilisée : la taxe est calculée à partir des colonnes "
                    "d'énergie.",
                )
            )
    incomes, weights = (table.column(name).to_numpy() for name in ("income", "household_weight"))
    median = weighted_median(incomes, weights)
    if median is not None and median < _LOWEST_MEDIAN_INCOME:
        income, (_, several) = number(median, ",.0f"), ROW_STANDS_FOR[unit_of(names)]
        found.append(
            Text(
                f"Half of the {several.en} have {income.en} EUR of income or less: "
                "it looks like a monthly income, and it is read as a yearly one.",
                f"La moitié des {several.fr} ont {income.fr} € de revenu ou moins : "
                "cela ressemble à un revenu mensuel, et il est lu comme un revenu annuel.",
            )
        )
    for column in fuels:
        if column.name in names and column.unit == _LITRES:
            high = table.column(column.name).to_numpy() > _MOST_LITRES
            if high.any():
                where, most = lines.named(high), number(_MOST_LITRES)
                found.append(
                    Text(
                        f"{column.name} is above {most.en} on {where.en}: "
                        "it looks like kWh, and it is read as litres per year.",
                        f"{column.name} dépasse {most.fr} ({where.fr}) : "
                        "cela ressemble à des kWh, et c'est lu comme des litres par an.",
                    )
                )
    return found
