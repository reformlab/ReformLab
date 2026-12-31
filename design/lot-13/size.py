# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Time and memory of OpenFisca on INVENTED families: the four benefits of lot 14, every month of 2019.

Run: ``python design/lot-13/size.py 100000 25000``: the families, then how many are computed at once.
Ages, incomes and jobs are made up, so the amounts mean nothing and are not printed.
"""

import gc
import resource
import sys
import time

import numpy as np
from openfisca_core.simulation_builder import SimulationBuilder
from openfisca_france import FranceTaxBenefitSystem

ROLES = {
    "famille": ("demandeur", "conjoint", "enfant"),
    "foyer_fiscal": ("declarant_principal", "conjoint", "personne_a_charge"),
    "menage": ("personne_de_reference", "conjoint", "enfant"),
}


def compute(system: FranceTaxBenefitSystem, families: int, draw: np.random.Generator) -> int:
    """Compute the benefits of these families, and return how many persons they have."""
    children = draw.choice([1, 2, 3, 4], families, p=[0.4, 0.4, 0.15, 0.05])
    couple = draw.random(families) < 0.75
    size = 1 + couple + children
    family = np.repeat(np.arange(families), size)
    place = np.arange(len(family)) - np.repeat(np.cumsum(size) - size, size)
    role = np.where(place == 0, 0, np.where((place == 1) & couple[family], 1, 2))
    child = role == 2
    months = np.where(child, draw.integers(0, 252, len(family)), draw.integers(300, 660, len(family)))
    pay = np.where(child, 0, draw.gamma(2, 11_000, len(family)) * (draw.random(len(family)) < 0.8))

    builder = SimulationBuilder()
    builder.create_entities(system)
    builder.declare_person_entity("individu", range(len(family)))
    for entity, names in ROLES.items():
        group = builder.declare_entity(entity, np.arange(families))
        builder.join_with_persons(group, family, np.array(names)[role])
    simulation = builder.build(system)
    born = np.datetime64("2019-12", "M") - months
    simulation.set_input("date_naissance", "ETERNITY", born.astype("datetime64[D]"))
    for year in ("2017", "2018", "2019"):
        simulation.set_input("salaire_imposable", year, pay)
    for name in ("af", "cf", "ars", "paje_base"):
        simulation.calculate_add(name, "2019")
    return len(family)


def main(families: int, at_once: int) -> None:
    start, draw, system, persons = time.time(), np.random.default_rng(0), FranceTaxBenefitSystem(), 0
    for number in range(0, families, at_once):
        persons += compute(system, min(at_once, families - number), draw)
        gc.collect()  # without it the memory of each block stays: 5.4 GB for 200,000 families
        memory = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6
        if memory > 3.5:
            raise MemoryError(f"{memory:.1f} GB after {number + at_once:,} families: stopped before 4 GB")
    print(
        f"{families:,} families, {persons:,} persons, {at_once:,} at once: "
        f"{time.time() - start:.0f} s, {memory:.1f} GB"
    )


if __name__ == "__main__":
    main(int(sys.argv[1]), int(sys.argv[2]))
