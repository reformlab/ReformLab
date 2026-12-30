# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The carbon tax paid by each household, and what is paid back to it.

For each row, summed over the fuels that the policy covers::

    tax = quantity x kg of CO2 per unit / 1000 x rate x (1 - exemption) x multiplier of the tenth

``disposable_income = income - tax + redistribution``: ``income`` is the disposable income
before the tax, so no tax-benefit model is needed.
"""

from __future__ import annotations

import math
from collections.abc import Collection, Mapping, Sequence
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc

from reformlab.data.emission_factors import (
    HOUSEHOLD_FUEL_FACTORS,
    HOUSEHOLD_FUEL_FACTORS_SOURCE,
    KG_CO2_PER_UNIT,
)
from reformlab.data.weights import (
    WEIGHT_COLUMN,
    household_tenths,
    household_weights,
    numbers,
    tenths_by,
)
from reformlab.templates.schema import CarbonTaxParameters
from reformlab.text import Text, listed, number

# Total household emissions, in tonnes of CO2 per year.
EMISSIONS_COLUMN = "carbon_emissions"

# The fuel that a policy covers or exempts, for each energy column
_COLUMN_TO_CATEGORY = {
    "energy_transport_fuel": "transport_fuel",
    "energy_transport_diesel": "transport_fuel",
    "energy_heating_fuel": "heating_fuel",
    "energy_natural_gas": "natural_gas",
}
# Diesel is taxed as transport fuel, with its own emission factor.
ENERGY_COLUMN_TO_FACTOR = {**_COLUMN_TO_CATEGORY, "energy_transport_diesel": "transport_diesel"}

_TENTHS = tuple(f"decile_{tenth}" for tenth in range(1, 11))
_MULTIPLIERS = "progressive_rate_multipliers"


def rate_of_year(rate_schedule: Mapping[int, float], year: int) -> float:
    """Return the rate of one year, in EUR per tonne of CO2.

    A year without a rate is refused. Reading it as a rate of zero would show a tax that
    has not started yet as the end of the one in force.

    Raises:
        ValueError: If the schedule has no rate for the year, or a negative one.
    """
    if year not in rate_schedule:
        known = listed([str(known_year) for known_year in sorted(rate_schedule)])
        raise ValueError(
            Text(
                f"The carbon tax has no rate for {year}{known.en and f', only for {known.en}'}. "
                f"Give a rate for {year} (0 for no tax), or simulate other years",
                f"La taxe carbone n'a pas de taux pour {year}{known.fr and f', seulement pour {known.fr}'}. "
                f"Donnez un taux pour {year} (0 pour aucune taxe), ou simulez d'autres années",
            )
        )
    rate = float(rate_schedule[year])
    if rate < 0:
        shown = number(rate, "g")
        raise ValueError(
            Text(
                f"The carbon tax has a negative rate for {year}: {shown.en}. Give 0 or more",
                f"La taxe carbone a un taux négatif pour {year} : {shown.fr}. Donnez 0 ou plus",
            )
        )
    return rate


def tax_by_row(
    population: pa.Table, policy: CarbonTaxParameters, year: int, deciles: np.ndarray
) -> np.ndarray:
    """Return the carbon tax of each row, in EUR per year.

    Raises:
        ValueError: If the policy has no rate for the year, or if it treats fuels
            differently but the population only has total emissions, or if a name or a
            number in the policy is wrong.
    """
    _check(policy)
    rate = rate_of_year(policy.rate_schedule, year)
    if _has_only_total_emissions(population):
        if policy.exemptions or not {*_COLUMN_TO_CATEGORY.values()} <= {*policy.covered_categories}:
            raise ValueError(
                "a tax with an exemption, or on some fuels only, needs the energy used by fuel, "
                f"and this population only has total emissions ({EMISSIONS_COLUMN})"
            )
        tax = numbers(population, EMISSIONS_COLUMN) * rate
    else:
        tax = np.zeros(population.num_rows)
        for column, category in _COLUMN_TO_CATEGORY.items():
            if column in population.column_names and category in policy.covered_categories:
                tonnes = KG_CO2_PER_UNIT[ENERGY_COLUMN_TO_FACTOR[column]] / 1000
                fuel_rate = max(0.0, rate * (1 - _exemption(policy, category)))
                tax = tax + numbers(population, column) * (tonnes * fuel_rate)
    return np.asarray(tax * _by_tenth(_rate_multipliers(policy), deciles))


def missing_columns(columns: Collection[str]) -> list[str]:
    """Return the columns a population lacks to simulate a carbon tax on it."""
    missing = [name for name in ("household_id", "income") if name not in columns]
    if {EMISSIONS_COLUMN, *_COLUMN_TO_CATEGORY}.isdisjoint(columns):
        missing.append(EMISSIONS_COLUMN)
    return missing


def simulate_household_carbon_tax(
    population: pa.Table, policy: CarbonTaxParameters, year: int
) -> tuple[pa.Table, dict[str, Any]]:
    """Apply a carbon tax to a table with one row per household.

    Args:
        population: ``household_id``, ``income`` and either energy columns or
            ``carbon_emissions`` (tCO2 per year). An optional ``household_weight`` says how
            many households a row stands for; the revenue and the dividend then cover the
            whole population.
        policy: Carbon tax parameters.
        year: Simulated year.

    Returns:
        The household results, and the assumptions behind them.

    Raises:
        ValueError: If the population or the policy cannot give a correct tax.
    """
    columns = set(population.column_names)
    if missing := missing_columns(columns):
        absent, others = listed(missing), ", ".join(_COLUMN_TO_CATEGORY)
        raise ValueError(
            Text(
                f"The population has no {absent.en}. {EMISSIONS_COLUMN} is in tCO2 per year; any of {others} "
                "can replace it",
                f"La population n'a pas de colonne {absent.fr}. {EMISSIONS_COLUMN} est en tCO2 par an ; une "
                f"de ces colonnes peut la remplacer : {others}",
            )
        )
    used = columns & {"household_id", "income", WEIGHT_COLUMN, EMISSIONS_COLUMN, *_COLUMN_TO_CATEGORY}
    if with_nulls := sorted(name for name in used if population.column(name).null_count):
        names = listed(with_nulls)
        raise ValueError(
            Text(
                f"The population has missing values in {names.en}",
                f"La population a des valeurs manquantes dans {names.fr}",
            )
        )
    if not policy.covered_categories:
        raise ValueError(
            Text("The carbon tax applies to no fuel", "La taxe carbone ne s'applique à aucune énergie")
        )

    weights = household_weights(population)
    income = numbers(population, "income")
    deciles = household_tenths(population)
    tax = tax_by_row(population, policy, year, deciles)
    redistribution = _redistribution(policy, float(tax @ weights), deciles, weights)

    households = pa.table(
        {
            "household_id": population.column("household_id"),
            # The same memory every year, for a column that does not change
            "income": pc.cast(population.column("income"), pa.float64()),
            "carbon_tax": tax,
            "redistribution": redistribution,
            "disposable_income": income + (redistribution - tax),
        }
    )
    if WEIGHT_COLUMN in columns:
        households = households.append_column(WEIGHT_COLUMN, population.column(WEIGHT_COLUMN))
    return households, _assumptions(population, weights)


def _has_only_total_emissions(population: pa.Table) -> bool:
    columns = set(population.column_names)
    return EMISSIONS_COLUMN in columns and columns.isdisjoint(_COLUMN_TO_CATEGORY)


def _check(policy: CarbonTaxParameters) -> None:
    """Refuse a name or a number that the tax would leave out, or read as another one, without a word."""
    fuels = tuple(dict.fromkeys(_COLUMN_TO_CATEGORY.values()))
    for category in policy.covered_categories:
        _check_name("covered_categories", category, fuels)
    for exemption in policy.exemptions:
        share = dict(exemption)
        _check_name("exemptions, category", share.pop("category", None), fuels)
        share.setdefault("rate_reduction", None)
        _check_numbers("exemptions", share, ("rate_reduction",), highest=1)
    for threshold in policy.thresholds:
        multipliers = dict(threshold)
        _check_name("thresholds, name", multipliers.pop("name", None), (_MULTIPLIERS,))
        _check_numbers("thresholds", multipliers, _TENTHS)
    _check_numbers("income_weights", policy.income_weights, _TENTHS)
    named = [*(one["category"] for one in policy.exemptions), *(one["name"] for one in policy.thresholds)]
    if twice := [name for name in fuels + (_MULTIPLIERS,) if named.count(name) > 1]:
        raise ValueError(
            Text(
                f"exemptions, thresholds: '{twice[0]}' is given twice. Give it once",
                f"exemptions, thresholds : « {twice[0]} » est donné deux fois. Donnez-le une fois",
            )
        )


def _check_name(where: str, name: Any, known: Sequence[str]) -> None:
    if name not in known:
        right = Text("decile_1 to decile_10", "decile_1 à decile_10") if known is _TENTHS else listed(known)
        raise ValueError(
            Text(
                f"{where}: '{name}' does not exist. Use {right.en}",
                f"{where} : « {name} » n'existe pas. Utilisez {right.fr}",
            )
        )


def _check_numbers(
    where: str, given: Mapping[str, Any], known: Sequence[str], highest: float = math.inf
) -> None:
    for name, value in given.items():
        _check_name(where, name, known)
        if not isinstance(value, int | float) or not 0 <= value <= highest or value == math.inf:
            bounds = Text("0 or more", "0 ou plus")
            if highest < math.inf:
                bounds = Text(f"from 0 to {highest}", f"de 0 à {highest}")
            raise ValueError(
                Text(
                    f"{where}: {name} is {value!r}. Give a number, {bounds.en}",
                    f"{where} : {name} vaut {value!r}. Donnez un nombre, {bounds.fr}",
                )
            )


def _exemption(policy: CarbonTaxParameters, category: str) -> float:
    """Return the share of the rate that a fuel does not pay, 0 without exemption."""
    for exemption in policy.exemptions:
        if exemption["category"] == category:
            return float(exemption["rate_reduction"])
    return 0.0


def _rate_multipliers(policy: CarbonTaxParameters) -> Mapping[str, Any]:
    """Return what multiplies the rate of each tenth, from the only threshold that a carbon tax can have."""
    return next(iter(policy.thresholds), {})


def _by_tenth(values: Mapping[str, Any], deciles: np.ndarray) -> np.ndarray:
    """Return the value of each row's tenth, 1 for a tenth without a value."""
    of_tenth = np.array([float(values.get(tenth, 1.0)) for tenth in _TENTHS])
    return np.asarray(of_tenth[deciles - 1])


def _redistribution(
    policy: CarbonTaxParameters, revenue: float, deciles: np.ndarray, weights: np.ndarray
) -> np.ndarray:
    """Return what each row gets back: the same for all, or more in some tenths."""
    if policy.income_weights and policy.redistribution_type != "progressive_dividend":
        raise ValueError(
            Text(
                "income_weights share the revenue between tenths, and only the redistribution_type "
                "'progressive_dividend' does it: use this type, or give no income_weights. The threshold "
                f"'{_MULTIPLIERS}' changes the rate of a tenth",
                "income_weights partage la recette entre les dixièmes, et seul le redistribution_type "
                "« progressive_dividend » le fait : utilisez ce type, ou ne donnez pas income_weights. Le "
                f"seuil « {_MULTIPLIERS} » change le taux d'un dixième",
            )
        )
    if policy.redistribution_type == "":
        return np.zeros(len(deciles))
    if policy.redistribution_type == "lump_sum":
        shares = np.ones(len(deciles))
    elif policy.redistribution_type == "progressive_dividend":
        shares = _by_tenth(policy.income_weights, deciles)
    else:
        raise ValueError(
            Text(
                f"'{policy.redistribution_type}' is not a way to pay the revenue back: use 'lump_sum', "
                "'progressive_dividend', or nothing to keep the revenue",
                f"« {policy.redistribution_type} » n'est pas une façon de rendre la recette : utilisez "
                "« lump_sum », « progressive_dividend », ou rien pour conserver la recette",
            )
        )
    recipients = float(shares @ weights)
    if len(deciles) and recipients <= 0:
        raise ValueError(
            Text(
                "The shares of all tenths are 0, so nobody would get anything back",
                "La part de chaque dixième est 0 : personne ne recevrait rien",
            )
        )
    return shares * revenue / recipients


def _assumptions(population: pa.Table, weights: np.ndarray) -> dict[str, Any]:
    columns = set(population.column_names)
    households = number(weights.sum(), ",.0f")
    assumptions: dict[str, Any] = {
        "income_concept": Text(
            "Income is disposable income before the carbon tax",
            "Le revenu est le revenu disponible avant la taxe carbone",
        ),
        "behavioural_response": Text(
            "Households burn as much energy as before within the year, whatever the tax",
            "Les ménages consomment autant d'énergie qu'avant dans l'année, quelle que soit la taxe",
        ),
        "not_counted": Text(
            "VAT on the carbon tax is not counted, nor the tax paid by firms and administrations",
            "La TVA sur la taxe carbone n'est pas comptée, ni la taxe payée par les entreprises et les "
            "administrations",
        ),
        "household_weights": (
            Text(f"{WEIGHT_COLUMN}: {households.en} households", f"{WEIGHT_COLUMN} : {households.fr} ménages")
            if WEIGHT_COLUMN in columns
            else Text(
                "None: every row counts for one household", "Aucun : chaque ligne compte pour un ménage"
            )
        ),
        "tenths": (
            Text(
                "Households sorted by standard of living: income divided by consumption_units",
                "Ménages classés par niveau de vie : revenu divisé par consumption_units",
            )
            if tenths_by(columns) == "standard_of_living"
            else Text(
                "Households sorted by income: the population has no consumption_units",
                "Ménages classés par revenu : la population n'a pas de colonne consumption_units",
            )
        ),
    }
    if _has_only_total_emissions(population):
        emissions = Text(
            f"All of {EMISSIONS_COLUMN}, read as tCO2 per year",
            f"Toute la colonne {EMISSIONS_COLUMN}, lue en tCO2 par an",
        )
        return {**assumptions, "taxed_emissions": emissions}
    used = {factor for column, factor in ENERGY_COLUMN_TO_FACTOR.items() if column in columns}
    return {
        **assumptions,
        "emission_factors": {
            category: Text(
                f"{number(value, 'g').en} {unit} ({fuel.en})", f"{number(value, 'g').fr} {unit} ({fuel.fr})"
            )
            for category, value, unit, fuel in HOUSEHOLD_FUEL_FACTORS
            if category in used
        },
        "emission_factors_source": HOUSEHOLD_FUEL_FACTORS_SOURCE,
    }
