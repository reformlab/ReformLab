# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The computation engine: carbon taxes on households, taxes and benefits with OpenFisca.

Two kinds of population:

- **one row per household**, under the name ``default``: a carbon tax is computed by
  ``templates/carbon_tax/compute.py``, without OpenFisca. This is what the screen uses.
- **persons**, in a table named after the persons of OpenFisca (``individu``): OpenFisca
  computes current law. The columns ``famille_id`` and ``famille_role``, and the same for
  ``foyer_fiscal`` and ``menage``, say who belongs together; without any of them, each
  person lives alone. A table named after a group, with its ``_id`` column, gives the
  variables of the groups.

OpenFisca is imported at the first computation that needs it.
"""

from __future__ import annotations

import difflib
import importlib
from typing import Any

import pyarrow as pa

from reformlab.computation.exceptions import ApiMappingError, CompatibilityError
from reformlab.computation.openfisca_common import _check_version, _detect_openfisca_version
from reformlab.computation.types import ComputationResult, PolicyConfig, PopulationData

# OpenFisca adds up these periods to give the amount of a year.
_SHORTER_THAN_A_YEAR = ("month", "week", "weekday", "day")


class OpenFiscaApiAdapter:
    """See the module: one instance keeps the tax and benefit system in memory."""

    def __init__(
        self,
        *,
        country_package: str = "openfisca_france",
        output_variables: tuple[str, ...],
        skip_version_check: bool = False,
    ) -> None:
        if not output_variables:
            raise ApiMappingError(
                summary="No output variable",
                reason="output_variables is empty, so there is nothing to compute",
                fix="Give at least one variable of OpenFisca",
            )
        self._country_package = country_package
        self._output_variables = output_variables
        self._version = "unknown"
        self._loaded_system: Any = None
        if not skip_version_check:
            self._version = _detect_openfisca_version()
            _check_version(self._version)

    def version(self) -> str:
        """Return the version of OpenFisca-Core."""
        return self._version

    def compute(self, population: PopulationData, policy: PolicyConfig, period: int) -> ComputationResult:
        """Compute one year.

        Returns:
            The household results, or one table per kind of entity in ``entity_tables`` when
            OpenFisca is used; ``output_fields`` is then the table of the persons, if they
            have an output variable.

        Raises:
            ApiMappingError: If the population, the policy or the year cannot be used.
            CompatibilityError: If the country package is not installed.
        """
        if not 1000 <= period <= 9999:
            raise ApiMappingError(
                summary="Invalid period",
                reason=f"{period!r} is not a year with 4 digits",
                fix="Give a year such as 2024",
            )
        households = population.tables.get("default")
        if households is not None:
            return self._carbon_tax(households, policy, period)
        return self._current_law(population, policy, period)

    def _carbon_tax(self, households: pa.Table, policy: PolicyConfig, year: int) -> ComputationResult:
        from reformlab.templates.carbon_tax import simulate_household_carbon_tax
        from reformlab.templates.schema import CarbonTaxParameters

        if not isinstance(policy.policy, CarbonTaxParameters):
            raise ApiMappingError(
                summary="Policy not available for this population",
                reason=(
                    f"'{policy.name}' ({type(policy.policy).__name__}) cannot be "
                    "simulated on a population with one row per household"
                ),
                fix="Use a carbon tax template",
            )
        try:
            output, assumptions = simulate_household_carbon_tax(households, policy.policy, year)
        except ValueError as exc:
            raise ApiMappingError(
                summary="Carbon tax cannot be computed",
                reason=f"{policy.name}: {exc}",
                fix="Correct the policy parameters, the years simulated or the population file.",
            ) from exc
        return ComputationResult(
            output_fields=output,
            adapter_version=self._version,
            period=year,
            metadata={
                "source": "household_formula",
                "policy_name": policy.name,
                "assumptions": assumptions,
            },
        )

    def _current_law(self, population: PopulationData, policy: PolicyConfig, year: int) -> ComputationResult:
        from reformlab.templates.schema import PolicyParameters

        if policy.policy != PolicyParameters(rate_schedule={}):
            raise ApiMappingError(
                summary="Policy not applied",
                reason=(
                    f"'{policy.name}' would have no effect: OpenFisca runs current law, "
                    "it does not receive the parameters of the policy"
                ),
                fix=(
                    "Use a population with one row per household for a carbon tax, "
                    "or PolicyParameters(rate_schedule={}) to compute current law."
                ),
            )
        system = self._system()
        variables = self._variables(system)
        situation = _situation(population, system, str(year))

        from openfisca_core.simulation_builder import SimulationBuilder

        simulation = SimulationBuilder().build_from_entities(system, situation)
        columns: dict[str, dict[str, pa.Array]] = {}
        for name, variable in variables.items():
            summed = str(variable.definition_period) in _SHORTER_THAN_A_YEAR
            calculate = simulation.calculate_add if summed else simulation.calculate
            columns.setdefault(variable.entity.plural, {})[name] = pa.array(calculate(name, str(year)))
        tables = {entity: pa.table(arrays) for entity, arrays in columns.items()}
        persons = system.person_entity.plural
        return ComputationResult(
            output_fields=tables.get(persons, next(iter(tables.values()))),
            adapter_version=self._version,
            period=year,
            metadata={
                "source": "api",
                "policy_name": policy.name,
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
                raise CompatibilityError(
                    expected=self._country_package,
                    actual="not-installed",
                    details=(
                        f"Country package '{self._country_package}' is not installed. "
                        "Install it with: uv sync --extra openfisca"
                    ),
                ) from exc
            self._loaded_system = package.CountryTaxBenefitSystem()
        return self._loaded_system

    def _variables(self, system: Any) -> dict[str, Any]:
        """Return the output variables, refusing the names that OpenFisca does not have."""
        unknown = [name for name in self._output_variables if name not in system.variables]
        if unknown:
            close = {name: difflib.get_close_matches(name, system.variables) for name in unknown}
            raise ApiMappingError(
                summary="Unknown output variables",
                reason=f"{self._country_package} has no variable {', '.join(unknown)}",
                fix="; ".join(
                    f"instead of {name}, did you mean {', '.join(names)}?" if names else f"remove {name}"
                    for name, names in close.items()
                ),
            )
        return {name: system.variables[name] for name in self._output_variables}


def _situation(population: PopulationData, system: Any, year: str) -> dict[str, Any]:
    """Describe the population as OpenFisca reads it: entities by plural name, then by identifier."""
    entities = {name: entity for entity in system.entities for name in (entity.key, entity.plural)}
    if unknown := sorted(set(population.tables) - set(entities)):
        raise ApiMappingError(
            summary="Unknown tables in the population",
            reason=f"{', '.join(unknown)} is not a kind of entity of OpenFisca",
            fix=f"Name each table {', '.join(entity.key for entity in system.entities)}",
        )
    tables = {entities[name].key: table for name, table in population.tables.items()}
    person = system.person_entity
    persons = tables.pop(person.key, None)
    if persons is None:
        raise ApiMappingError(
            summary="No table of persons",
            reason=f"OpenFisca needs persons, and the population only has {', '.join(tables)}",
            fix=f"Add a table named {person.key}, with one row per person",
        )

    membership = _membership_columns(persons, system.group_entities)
    if tables and not membership:
        raise ApiMappingError(
            summary="Persons without a group",
            reason=f"nothing says to which {' or '.join(tables)} each person belongs",
            fix=f"Add the columns {', '.join(f'{key}_id and {key}_role' for key in tables)} to the persons",
        )
    names = [f"{person.key}_{row}" for row in range(persons.num_rows)]
    own = persons.drop_columns([column for pair in membership.values() for column in pair])
    situation = {person.plural: dict(zip(names, _values(own, year), strict=True))}
    for group in system.group_entities if membership else ():
        groups = _groups(persons, names, group, *membership[group.key])
        if group.key in tables:
            _add_group_values(groups, tables[group.key], group, year)
        situation[group.plural] = {f"{group.key}_{identifier}": groups[identifier] for identifier in groups}
    return situation


def _membership_columns(persons: pa.Table, groups: list[Any]) -> dict[str, tuple[str, str]]:
    """Return the two columns of each group, or nothing when the persons have none of them."""
    wanted = {group.key: (f"{group.key}_id", f"{group.key}_role") for group in groups}
    columns = [column for pair in wanted.values() for column in pair]
    missing = [column for column in columns if column not in persons.column_names]
    if len(missing) == len(columns):
        return {}
    if missing:
        raise ApiMappingError(
            summary="Columns missing to say who belongs together",
            reason=f"the table of persons has no {', '.join(missing)}",
            fix=f"Give all of {', '.join(columns)}, or none if each person lives alone",
        )
    return wanted


def _groups(
    persons: pa.Table, names: list[str], group: Any, id_column: str, role_column: str
) -> dict[Any, dict[str, Any]]:
    """Return the persons of each group by role, groups in the order of their identifiers."""
    roles = sorted(role.plural or role.key for role in group.roles)
    found: dict[Any, dict[str, Any]] = {}
    identifiers, given = persons[id_column].to_pylist(), persons[role_column].to_pylist()
    for row, (name, identifier, role) in enumerate(zip(names, identifiers, given, strict=True)):
        if identifier is None or role not in roles:
            raise ApiMappingError(
                summary=f"Person without a place in a {group.key}",
                reason=f"row {row} has {id_column}={identifier!r} and {role_column}={role!r}",
                fix=f"Fill both columns in every row; the roles are {', '.join(roles)}",
            )
        found.setdefault(identifier, {}).setdefault(role, []).append(name)
    return {identifier: found[identifier] for identifier in sorted(found)}


def _add_group_values(groups: dict[Any, dict[str, Any]], table: pa.Table, group: Any, year: str) -> None:
    """Add to each group its own variables, matched by identifier."""
    id_column = f"{group.key}_id"
    identifiers = table[id_column].to_pylist() if id_column in table.column_names else []
    if len(identifiers) != len(groups) or set(identifiers) != set(groups):
        raise ApiMappingError(
            summary=f"The table {group.key} does not match the persons",
            reason=f"its column {id_column} must have each {id_column} of the persons, once",
            fix=f"Give one row to each {group.key}, with its {id_column}",
        )
    for identifier, values in zip(identifiers, _values(table.drop_columns([id_column]), year), strict=True):
        groups[identifier].update(values)


def _values(table: pa.Table, year: str) -> list[dict[str, dict[str, Any]]]:
    """Return the variables of each row, for this year."""
    if not table.num_columns:
        return [{} for _ in range(table.num_rows)]
    return [{name: {year: value} for name, value in row.items()} for row in table.to_pylist()]
