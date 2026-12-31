# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The computation engine: formulas on households, taxes and benefits with OpenFisca.

Three kinds of population:

- **one row per household**, under the name ``default``: a formula of
  ``templates/household_policies.py`` computes the policy, without OpenFisca.
- **one row per tax household**, under the same name and with ``tax_parts``: OpenFisca computes
  the income tax twice, with the law in force and with the changes of a reform.
- **persons**, in a table named after the persons of OpenFisca (``individu``): OpenFisca
  computes current law. The columns ``famille_id`` and ``famille_role``, and the same for
  ``foyer_fiscal`` and ``menage``, say who belongs together; without any of them, each
  person lives alone. A table named after a group, with its ``_id`` column, gives the
  variables of the groups.

OpenFisca is imported at the first computation that needs it.
"""

from __future__ import annotations

import difflib
import gc
import importlib.metadata
from collections.abc import Collection, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc

from reformlab.computation.example_families import Family, Varied, compare
from reformlab.computation.exceptions import ApiMappingError, EngineNotInstalledError
from reformlab.computation.openfisca_corrections import corrected
from reformlab.computation.tax_households import (
    as_openfisca_reads_it,
    assumptions,
    check_income_and_parts,
    with_changes,
)
from reformlab.computation.types import ComputationResult, PopulationData
from reformlab.data.weights import TAX_PARTS, unit_of
from reformlab.population.table import check_table
from reformlab.templates.current_law import CURRENT_LAW_INCOME, given_by_law
from reformlab.templates.household_policies import POLICIES
from reformlab.templates.schema import PolicyConfig, TaxBenefitParameters
from reformlab.templates.tax_benefit import INCOME_YEAR, TAX_PARAMETERS
from reformlab.text import Text, Written, in_both, listed, said

# OpenFisca adds up these periods to give the amount of a year.
_SHORTER_THAN_A_YEAR = ("month", "week", "weekday", "day")
# The income tax of France takes about 1 GB, which the system keeps for the thread that used it. A server
# answers each request in its own thread: computed there, two ranges asked together held 2.6 GB, not 1.6
_ONE_AT_A_TIME = ThreadPoolExecutor(1, "openfisca")
CANNOT_BE_COMPUTED = Text("A policy cannot be computed", "Une politique ne peut pas être calculée")


class OpenFiscaApiAdapter:
    """See the module: one instance keeps the tax and benefit system in memory."""

    def __init__(
        self,
        *,
        country_package: str = "openfisca_france",
        output_variables: tuple[str, ...],
    ) -> None:
        if not output_variables:
            raise ApiMappingError(
                Text("No output variable", "Aucune variable à calculer"),
                Text("output_variables is empty", "output_variables est vide"),
                Text("Give at least one variable of OpenFisca", "Donnez au moins une variable d'OpenFisca"),
            )
        self._country_package = country_package
        self._output_variables = output_variables
        self._version = _installed_versions("openfisca-core", country_package.replace("_", "-"))
        self._loaded_system: Any = None

    def version(self) -> str:
        """Return the versions of OpenFisca and of the package that holds the law of the country."""
        return self._version

    def compute(self, population: PopulationData, policy: PolicyConfig, period: int) -> ComputationResult:
        """Compute one year.

        Returns:
            The household results, or one table per kind of entity in ``entity_tables`` when
            OpenFisca is used; ``output_fields`` is then the table of the persons, if they
            have an output variable.

        Raises:
            ApiMappingError: If the population, the policy or the year cannot be used.
            EngineNotInstalledError: If the country package is not installed.
        """
        if not 1000 <= period <= 9999:
            raise ApiMappingError(
                Text("This year cannot be simulated", "Cette année ne peut pas être simulée"),
                Text(f"{period} is not a year with 4 digits", f"{period} n'est pas une année à 4 chiffres"),
                Text("Give a year such as 2026", "Donnez une année comme 2026"),
            )
        households = population.tables.get("default")
        if households is not None and isinstance(policy.policy, TaxBenefitParameters):
            return self._tax_reform(households, policy.name, policy.policy, period)
        if households is not None:
            return self._on_households(households, policy, period)
        return self._current_law(population, policy, period)

    def _on_households(self, households: pa.Table, policy: PolicyConfig, year: int) -> ComputationResult:
        type_, name = policy.policy.policy_type, in_both(policy.name)
        if type_ == "carbon_tax" and unit_of(households.column_names) == "tax_household":
            raise ApiMappingError(
                Text(
                    "This population cannot pay a carbon tax",
                    "Cette population ne peut pas payer de taxe carbone",
                ),
                Text(
                    f"'{name.en}' is a tax on energy, and these tax households only say what they earn, "
                    "not the fuels they burn",
                    f"« {name.fr} » est une taxe sur l'énergie, et ces foyers fiscaux ne disent que leurs "
                    "revenus, pas les énergies qu'ils consomment",
                ),
                Text(
                    "Choose a population of households, or a reform of the income tax",
                    "Choisissez une population de ménages, ou une réforme de l'impôt sur le revenu",
                ),
            )
        formula = POLICIES[type_].formula if type_ in POLICIES else None
        if formula is None:
            computed = listed([about.name for about in POLICIES.values() if about.formula])
            raise ApiMappingError(
                Text(f"'{name.en}' cannot be simulated", f"« {name.fr} » ne peut pas être simulée"),
                Text(
                    f"On a population with one row per household, ReformLab computes: {computed.en}",
                    f"Sur une population avec une ligne par ménage, ReformLab calcule : {computed.fr}",
                ),
                Text("Keep only these policies", "Ne gardez que ces politiques"),
            )
        try:
            output, assumptions = formula(households, policy.policy, year)
        except ValueError as exc:
            why = said(exc)
            raise ApiMappingError(
                CANNOT_BE_COMPUTED,
                Text(f"{name.en}: {why.en}", f"{name.fr} : {why.fr}"),
                Text(
                    "Correct the policy, the years simulated or the file of the population",
                    "Corrigez la politique, les années simulées ou le fichier de la population",
                ),
            ) from exc
        return ComputationResult(
            output_fields=output,
            adapter_version=self._version,
            period=year,
            metadata={
                "source": "household_formula",
                "policy_name": str(policy.name),
                "assumptions": assumptions,
            },
        )

    def _tax_reform(
        self, households: pa.Table, name: Written, reform: TaxBenefitParameters, year: int
    ) -> ComputationResult:
        """Compute the income tax with the law in force, then with the changes, on the same incomes."""
        if unit_of(households.column_names) != "tax_household":
            raise ApiMappingError(
                Text(
                    "This population cannot show a reform of the income tax",
                    "Cette population ne permet pas de simuler une réforme de l'impôt sur le revenu",
                ),
                Text(
                    f"'{in_both(name).en}' changes what each tax declaration pays, and the rows of this "
                    "population are households: nothing says who declares with whom, nor their wages and "
                    "pensions",
                    f"« {in_both(name).fr} » change ce que paie chaque déclaration de revenus, et les lignes "
                    "de cette population sont des ménages : rien ne dit qui déclare avec qui, ni les "
                    "salaires et les pensions",
                ),
                Text(
                    "Choose a population of tax households, or a carbon tax",
                    "Choisissez une population de foyers fiscaux, ou une taxe carbone",
                ),
            )
        if year != INCOME_YEAR:
            raise ApiMappingError(
                Text(
                    f"The income tax of {year} is not simulated",
                    f"L'impôt sur le revenu de {year} n'est pas simulé",
                ),
                Text(
                    f"The incomes and the law are those of {INCOME_YEAR}, and nothing says how they change "
                    "in other years",
                    f"Les revenus et la loi sont ceux de {INCOME_YEAR}, et rien ne dit comment ils changent "
                    "les autres années",
                ),
                Text(
                    f"Simulate {INCOME_YEAR} alone: it is the first year and the last one",
                    f"Ne simulez que {INCOME_YEAR} : c'est la première année et la dernière",
                ),
            )
        households = check_table(households).households  # a table in memory was not read from a file
        today = self.income_tax(households)
        check_income_and_parts(households, today)
        income, tax = today["income"], self.income_tax(households, reform.changes)["income_tax"]
        return ComputationResult(
            output_fields=pa.table(
                {
                    "household_id": households["household_id"],
                    "income": income,
                    TAX_PARTS: today[TAX_PARTS],
                    "income_tax": tax,
                    "disposable_income": pc.subtract(income, tax),
                    CURRENT_LAW_INCOME: pc.subtract(income, today["income_tax"]),
                    given_by_law("tax_benefit"): pc.negate(today["income_tax"]),
                }
            ),
            adapter_version=self._version,
            period=year,
            metadata={"source": "api", "policy_name": str(name), "assumptions": assumptions(reform.changes)},
        )

    def income_tax(self, households: pa.Table, changes: Mapping[str, float] | None = None) -> pa.Table:
        """Return the reference tax income, the parts and the tax of each tax household.

        With the law of ``INCOME_YEAR``, or with other values of some of its parameters. The program computes
        one at a time: a second request waits.
        """
        return _ONE_AT_A_TIME.submit(self._income_tax, households, changes).result()

    def example_families(
        self, families: Sequence[Family], changes: Mapping[str, float], varied: Varied | None = None
    ) -> tuple[pa.Table, pa.Table | None]:
        """Compute what families receive and pay: see ``example_families.py``. A second request waits."""
        return _ONE_AT_A_TIME.submit(lambda: compare(self._system(), families, changes, varied)).result()

    def _income_tax(self, households: pa.Table, changes: Mapping[str, float] | None) -> pa.Table:
        law = self._system()
        if changes:
            values = {TAX_PARAMETERS[name].path: value for name, value in changes.items()}
            law = with_changes(law, values, INCOME_YEAR, INCOME_YEAR)
        due = "impot_revenu_restant_a_payer"  # nothing is asked for when the tax is under 61 EUR
        persons = as_openfisca_reads_it(households, INCOME_YEAR)
        # The contribution on high incomes can be smoothed over three years, if the tax household asks for
        # it. Nobody does here, but OpenFisca would compute the two years before: 20 times longer, 7 GB
        not_used = [("rfr", INCOME_YEAR - 1), ("rfr", INCOME_YEAR - 2)]
        result = _calculate(law, persons, ("rfr", "nbptr", due), INCOME_YEAR, not_used)["foyers_fiscaux"]
        gc.collect()  # a simulation of OpenFisca refers to itself: 500 MB would stay until Python looks
        # OpenFisca counts what people receive: a tax is negative, and minus zero is zero
        tax = pc.add(pc.negate(result[due]), 0.0)
        return pa.table({"income": result["rfr"], TAX_PARTS: result["nbptr"], "income_tax": tax})

    def _current_law(self, population: PopulationData, policy: PolicyConfig, year: int) -> ComputationResult:
        from reformlab.templates.schema import PolicyParameters

        if policy.policy != PolicyParameters(rate_schedule={}):
            name = in_both(policy.name)
            raise ApiMappingError(
                Text(f"'{name.en}' would have no effect", f"« {name.fr} » n'aurait aucun effet"),
                Text(
                    "OpenFisca computes current law: it does not receive the parameters of the policy",
                    "OpenFisca calcule la loi actuelle : il ne reçoit pas les paramètres de la politique",
                ),
                Text(
                    "Use a population with one row per household for a carbon tax, "
                    "or PolicyParameters(rate_schedule={}) to compute current law",
                    "Prenez une population avec une ligne par ménage pour une taxe carbone, "
                    "ou PolicyParameters(rate_schedule={}) pour calculer la loi actuelle",
                ),
            )
        system = self._system()
        self._check_outputs(system)
        tables = _calculate(system, population, self._output_variables, year)
        persons = system.person_entity.plural
        return ComputationResult(
            output_fields=tables.get(persons, next(iter(tables.values()))),
            adapter_version=self._version,
            period=year,
            metadata={
                "source": "api",
                "policy_name": str(policy.name),
                "country_package": self._country_package,
            },
            entity_tables=tables,
        )

    def _system(self) -> Any:
        """Return the taxes and benefits of the country, loaded once."""
        if self._loaded_system is None:
            try:
                package = importlib.import_module(self._country_package)
            except ImportError as exc:
                raise EngineNotInstalledError(self._country_package) from exc
            system = package.CountryTaxBenefitSystem()
            self._loaded_system = corrected(system) if self._country_package == "openfisca_france" else system
        return self._loaded_system

    def _check_outputs(self, system: Any) -> None:
        """Refuse the names of output variables that OpenFisca does not have."""
        unknown = [name for name in self._output_variables if name not in system.variables]
        if unknown:
            close = {name: difflib.get_close_matches(name, system.variables) for name in unknown}
            raise ApiMappingError(
                Text("Unknown output variables", "Variables à calculer inconnues"),
                Text(
                    f"{self._country_package} has no variable {', '.join(unknown)}",
                    f"{self._country_package} n'a pas de variable {', '.join(unknown)}",
                ),
                Text(
                    "; ".join(
                        f"instead of {name}, did you mean {', '.join(names)}?" if names else f"remove {name}"
                        for name, names in close.items()
                    ),
                    " ; ".join(
                        f"au lieu de {name}, vouliez-vous dire {', '.join(names)} ?"
                        if names
                        else f"retirez {name}"
                        for name, names in close.items()
                    ),
                ),
            )


def _installed_versions(core: str, country: str) -> str:
    try:
        core_version = importlib.metadata.version(core)
    except importlib.metadata.PackageNotFoundError as exc:
        raise EngineNotInstalledError(core) from exc
    try:
        return f"{core} {core_version}, {country} {importlib.metadata.version(country)}"
    except importlib.metadata.PackageNotFoundError:  # the first computation that needs it will say so
        return f"{core} {core_version}"


def _calculate(
    system: Any,
    population: PopulationData,
    names: tuple[str, ...],
    year: int,
    not_used: Collection[tuple[str, int]] = (),
) -> dict[str, pa.Table]:
    """Return these variables of OpenFisca for a year, one table per kind of entity.

    ``not_used`` gives variables and years that do not count in the result: they are zero, not computed.
    """
    simulation = _simulation(population, system, str(year))
    for name, of_year in not_used:
        simulation.set_input(name, str(of_year), np.zeros(simulation.populations["foyer_fiscal"].count))
    columns: dict[str, dict[str, pa.Array]] = {}
    for name in names:
        variable = system.variables[name]
        summed = str(variable.definition_period) in _SHORTER_THAN_A_YEAR
        calculate = simulation.calculate_add if summed else simulation.calculate
        columns.setdefault(variable.entity.plural, {})[name] = pa.array(calculate(name, str(year)))
    return {entity: pa.table(arrays) for entity, arrays in columns.items()}


def _simulation(population: PopulationData, system: Any, year: str) -> Any:
    """Give the population to OpenFisca, one column at a time."""
    from openfisca_core.simulation_builder import SimulationBuilder

    persons, tables = _tables(population, system)
    membership = _membership_columns(persons, system.group_entities)
    if tables and not membership:
        columns = listed([f"{key}_{end}" for key in tables for end in ("id", "role")])
        raise ApiMappingError(
            Text("Persons without a group", "Des personnes n'ont pas de groupe"),
            Text(
                f"Nothing says to which {' or '.join(tables)} each person belongs",
                f"Rien ne dit à quel groupe chaque personne appartient : {', '.join(tables)}",
            ),
            Text(
                f"Add the columns {columns.en} to the persons",
                f"Ajoutez à la table des personnes les colonnes {columns.fr}",
            ),
        )
    builder = SimulationBuilder()
    builder.create_entities(system)
    builder.declare_person_entity(system.person_entity.key, range(persons.num_rows))
    inputs = [persons.drop_columns([column for pair in membership.values() for column in pair])]
    for group in system.group_entities:
        if membership:
            identifiers, roles = _places(persons, group, *membership[group.key])
        else:  # each person lives alone, in the first role
            identifiers = np.arange(persons.num_rows)
            roles = np.full(persons.num_rows, group.flattened_roles[0].key)
        known = np.unique(identifiers)
        builder.join_with_persons(builder.declare_entity(group.key, known), identifiers, roles)
        if group.key in tables:
            inputs.append(_in_order(tables[group.key], group, known))
    simulation = builder.build(system)
    for table in inputs:
        for name in table.column_names:
            values = np.asarray(table[name])
            kinds = getattr(system.get_variable(name), "possible_values", None)
            simulation.set_input(name, year, kinds.encode(values.astype(str)) if kinds else values)
    return simulation


def _tables(population: PopulationData, system: Any) -> tuple[pa.Table, dict[str, pa.Table]]:
    """Return the table of the persons, and those of the groups by the name of their entity."""
    entities = {name: entity for entity in system.entities for name in (entity.key, entity.plural)}
    if unknown := sorted(set(population.tables) - set(entities)):
        known = ", ".join(entity.key for entity in system.entities)
        raise ApiMappingError(
            Text("Unknown tables in the population", "Tables inconnues dans la population"),
            Text(
                f"OpenFisca has no entity called {', '.join(unknown)}",
                f"OpenFisca n'a pas d'entité appelée {', '.join(unknown)}",
            ),
            Text(f"Name each table among {known}", f"Nommez chaque table parmi {known}"),
        )
    tables = {entities[name].key: table for name, table in population.tables.items()}
    person = system.person_entity.key
    if person not in tables:
        raise ApiMappingError(
            Text("No table of persons", "Il n'y a pas de table des personnes"),
            Text(
                f"OpenFisca needs persons, and the population only has {', '.join(tables)}",
                f"OpenFisca a besoin de personnes, et la population n'a que {', '.join(tables)}",
            ),
            Text(
                f"Add a table named {person}, with one row per person",
                f"Ajoutez une table nommée {person}, avec une ligne par personne",
            ),
        )
    return tables.pop(person), tables


def _membership_columns(persons: pa.Table, groups: list[Any]) -> dict[str, tuple[str, str]]:
    """Return the two columns of each group, or nothing when the persons have none of them."""
    wanted = {group.key: (f"{group.key}_id", f"{group.key}_role") for group in groups}
    columns = [column for pair in wanted.values() for column in pair]
    missing = [column for column in columns if column not in persons.column_names]
    if len(missing) == len(columns):
        return {}
    if missing:
        raise ApiMappingError(
            Text(
                "Columns are missing to say who belongs together",
                "Il manque des colonnes pour former les groupes",
            ),
            Text(
                f"The table of persons has no {', '.join(missing)}",
                f"La table des personnes n'a pas de colonne {', '.join(missing)}",
            ),
            Text(
                f"Give all of {', '.join(columns)}, or none if each person lives alone",
                f"Donnez toutes les colonnes {', '.join(columns)}, ou aucune si chaque personne vit seule",
            ),
        )
    return wanted


def _places(persons: pa.Table, group: Any, id_column: str, role_column: str) -> tuple[np.ndarray, np.ndarray]:
    """Return the group of each person, and its exact role: the first declarant, the second..."""
    names = {role.plural or role.key: role for role in group.roles}
    given = np.asarray(persons[role_column].to_numpy(), dtype=object)
    empty = pc.is_null(persons[id_column], nan_is_null=True).to_numpy()
    if (wrong := empty | ~np.isin(given.astype(str), list(names))).any():
        row = int(np.argmax(wrong))
        identifier = persons[id_column][row].as_py()
        raise ApiMappingError(
            Text(
                f"Person without a place in a {group.key}", f"Une personne n'a pas de place dans {group.key}"
            ),
            Text(
                f"Row {row} has {id_column}={identifier!r} and {role_column}={given[row]!r}",
                f"La ligne {row} a {id_column}={identifier!r} et {role_column}={given[row]!r}",
            ),
            Text(
                f"Fill both columns in every row; the roles are {', '.join(sorted(names))}",
                f"Remplissez les deux colonnes à chaque ligne ; les rôles sont {', '.join(sorted(names))}",
            ),
        )
    identifiers = persons[id_column].to_numpy()
    exact = np.empty(len(given), dtype=object)
    for name, role in names.items():
        rows = np.flatnonzero(given == name)
        keys = [part.key for part in role.subroles or [role]]
        rank = _rank(identifiers[rows]) if role.subroles or role.max else np.zeros(len(rows), dtype=int)
        if (most := len(keys)) <= rank.max(initial=0):
            raise ApiMappingError(
                Text(f"Too many persons in a {group.key}", f"Trop de personnes dans {group.key}"),
                Text(
                    f"{id_column}={(full := identifiers[rows][rank >= most][0])!r} has more than {most} "
                    f"{name}",
                    f"{id_column}={full!r} a plus de {most} {name}",
                ),
                Text(
                    "Give the others another role, or their own group",
                    "Donnez aux autres un autre rôle, ou un groupe à eux",
                ),
            )
        exact[rows] = np.array(keys)[rank]
    return identifiers, exact.astype(str)


def _rank(identifiers: np.ndarray) -> np.ndarray:
    """Number the rows that share an identifier: 0, 1, 2..."""
    order = np.argsort(identifiers, kind="stable")
    _, first, count = np.unique(identifiers[order], return_index=True, return_counts=True)
    rank = np.empty(len(order), dtype=int)
    rank[order] = np.arange(len(order)) - np.repeat(first, count)
    return rank


def _in_order(table: pa.Table, group: Any, known: np.ndarray) -> pa.Table:
    """Return the variables of the groups, in the order of their identifiers."""
    id_column = f"{group.key}_id"
    given = table[id_column].to_numpy() if id_column in table.column_names else np.array([])
    order = np.argsort(given, kind="stable")
    if len(given) != len(known) or (given[order] != known).any():
        raise ApiMappingError(
            Text(
                f"The table {group.key} does not match the persons",
                f"La table {group.key} ne correspond pas aux personnes",
            ),
            Text(
                f"Its column {id_column} must have each {id_column} of the persons, once",
                f"Sa colonne {id_column} doit avoir une fois chaque {id_column} des personnes",
            ),
            Text(
                f"Give one row to each {group.key}, with its {id_column}",
                f"Donnez une ligne à chaque {group.key}, avec son {id_column}",
            ),
        )
    return table.drop_columns([id_column]).take(pa.array(order))
