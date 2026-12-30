# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A demo engine without OpenFisca: one rate on the emissions of each household."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from reformlab.computation.types import PopulationData


class SimpleCarbonTaxAdapter:
    """Demo engine that taxes the emissions of each household at the rate of the policy.

    The formula is::

        carbon_tax = carbon_emissions (tCO2 per year) × rate (EUR per tCO2)
        disposable_income = income − carbon_tax

    The rate comes from the ``rate_schedule`` of the policy, for the year simulated: a year
    without a rate is refused.

    Example::

        >>> adapter = SimpleCarbonTaxAdapter()
        >>> result = run_scenario(scenario, adapter=adapter, population=pop, seed=42)
    """

    def __init__(self, *, version_string: str = "simple-carbon-tax-v2") -> None:
        self._version_string = version_string

    def version(self) -> str:
        """Return adapter version string."""
        return self._version_string

    def compute(
        self,
        population: PopulationData,
        policy: Any,
        period: int,
    ) -> Any:
        """Apply the formula to each household.

        Args:
            population: Table with household_id, income and carbon_emissions (tCO2 per year).
            policy: PolicyConfig whose ``.policy`` has a ``rate_schedule`` (EUR per tCO2 by year).
            period: Simulation year.

        Raises:
            ConfigurationError: If the policy has no rates, or the population no usable household.
        """
        import pyarrow as pa

        from reformlab.computation.types import ComputationResult
        from reformlab.interfaces.errors import ConfigurationError
        from reformlab.templates.carbon_tax.compute import rate_of_year

        parameters = policy.policy

        def given(name: str) -> Any:
            return parameters.get(name) if isinstance(parameters, dict) else getattr(parameters, name, None)

        rates = given("rate_schedule")
        if not rates:
            raise ConfigurationError(
                field_path="policy.rate_schedule",
                expected="a rate in EUR per tCO2 for each year, e.g. {2025: 44.6}",
                actual=parameters,
                fix="Give the policy a rate_schedule",
            )
        ignored = [
            name
            for name in ("redistribution", "redistribution_type", "exemptions", "thresholds")
            if given(name)
        ]
        if ignored:
            raise ConfigurationError(
                field_path="policy",
                expected="a single rate on all emissions: the demo engine knows nothing else",
                actual=ignored,
                fix="Run this policy with OpenFisca (uv sync --extra openfisca), or remove these parameters",
            )
        # Keys are text when the policy was read from a JSON file
        try:
            rate = rate_of_year({int(year): value for year, value in rates.items()}, period)
        except ValueError as exc:
            raise ConfigurationError(
                field_path="policy.rate_schedule",
                expected=f"a rate for {period}",
                actual=sorted(rates),
                fix=str(exc),
            ) from exc

        required = {"household_id", "income", "carbon_emissions"}
        table = population.tables.get("default")
        if table is None or table.num_rows == 0 or not required <= set(table.column_names):
            raise ConfigurationError(
                field_path="population",
                expected=f"at least one household, with columns {sorted(required)}",
                actual="no household" if table is None or table.num_rows == 0 else table.column_names,
                fix="Provide a population with household_id, income and carbon_emissions (tCO2 per year)",
            )

        incomes = table.column("income").to_pylist()
        taxes = [emissions * rate for emissions in table.column("carbon_emissions").to_pylist()]
        return ComputationResult(
            output_fields=pa.table(
                {
                    "household_id": table.column("household_id"),
                    "year": pa.array([period] * table.num_rows, type=pa.int64()),
                    "income": pa.array(incomes, type=pa.float64()),
                    "carbon_tax": pa.array(taxes, type=pa.float64()),
                    "disposable_income": pa.array(
                        [income - tax for income, tax in zip(incomes, taxes, strict=True)], type=pa.float64()
                    ),
                }
            ),
            adapter_version=self._version_string,
            period=period,
            metadata={"source": "SimpleCarbonTaxAdapter", "rate": rate},
        )
