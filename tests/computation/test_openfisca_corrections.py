# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The law that every calculation reads (``-m integration``), on families by hand from the texts of law."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import pytest

from reformlab.computation.openfisca_api_adapter import OpenFiscaApiAdapter
from reformlab.computation.tax_households import with_changes

pytestmark = pytest.mark.integration

_MONTH = "2026-11"
_BASE = 478.16  # EUR: the monthly base of family benefits from April 2026


@pytest.fixture(scope="module")
def france() -> Any:
    return OpenFiscaApiAdapter(output_variables=("paje_base",))._system()  # what every calculation loads


def _of(law: Any, variable: str, births: Sequence[str]) -> float:
    """Return a benefit of a couple without income, by the birth of each child, in November 2026."""
    from openfisca_core.simulation_builder import SimulationBuilder

    children = [f"child {rank}" for rank in range(len(births))]
    born = {"one": "1986-01-01", "two": "1986-01-01", **dict(zip(children, births, strict=True))}
    simulation = SimulationBuilder().build_from_entities(
        law,
        {
            "individus": {who: {"date_naissance": {"ETERNITY": day}} for who, day in born.items()},
            "familles": {"family": {"parents": ["one", "two"], "enfants": children}},
            "foyers_fiscaux": {"home": {"declarants": ["one", "two"], "personnes_a_charge": children}},
            "menages": {"home": {"personne_de_reference": ["one"], "conjoint": ["two"], "enfants": children}},
        },
    )
    return float(simulation.calculate(variable, _MONTH)[0])


@pytest.mark.parametrize(
    ("births", "allowances"),
    [
        (["2027-03-15"], 0),  # expected
        (["2026-11-01"], 0),  # born this month: from the next one
        (["2026-10-31"], 1),
        (["2023-12-15"], 1),  # 3 next month: the last one
        (["2023-11-15"], 0),
        (["2024-06-15", "2026-02-15"], 1),  # one for the family
        (["2024-06-15", "2024-06-15"], 2),  # born together: one each
        (["2024-06-15", "2024-06-15", "2026-02-15"], 2),
        (["2023-11-15", "2023-11-15", "2026-02-15"], 1),  # the twins are 3
        (["2027-03-15", "2027-03-15"], 0),
    ],
)
def test_the_base_allowance_follows_the_months_of_the_law(
    france: Any, births: list[str], allowances: int
) -> None:
    assert _of(france, "paje_base", births) == pytest.approx(allowances * 0.4165 * _BASE, abs=0.01)


def test_the_family_supplement_wants_every_child_to_be_three(france: Any) -> None:
    three = ["2020-05-15", "2018-03-15", "2014-02-15"]
    supplement = _of(france, "cf", three)
    assert supplement == pytest.approx(0.6248 * _BASE, abs=0.01)
    assert _of(france, "cf", [*three, "2027-03-15"]) == supplement  # a child expected takes nothing away
    assert _of(france, "cf", [*three, "2024-06-15"]) == 0
    rate = "prestations_sociales.prestations_familiales.petite_enfance.paje.paje_cm.montant"
    ended = with_changes(france, {f"{rate}.allocation_base_taux_plein.apres_2018.taux": 0}, 2026, 2026)
    assert _of(ended, "paje_base", [*three, "2024-06-15"]) == _of(ended, "cf", [*three, "2024-06-15"]) == 0
