# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Network integration tests for the SDES data source loader.

These tests download real data from data.gouv.fr and validate
schema and basic structure. They are excluded from CI by default
(require ``pytest -m network``).

Implements Story 11.3 (Implement Eurostat, ADEME, SDES data source loaders).
"""

from __future__ import annotations

import pyarrow as pa
import pyarrow.compute as pc
import pytest

from reformlab.population.loaders.cache import SourceCache
from reformlab.population.loaders.sdes import (
    get_sdes_loader,
    make_sdes_config,
)


@pytest.mark.network()
class TestSDESNetworkDownload:
    """Real network downloads from data.gouv.fr."""

    def test_vehicle_fleet_download(self, source_cache: SourceCache) -> None:
        """Download the cars of private individuals (less than 30 MB)."""
        loader = get_sdes_loader("vehicle_fleet", cache=source_cache)
        config = make_sdes_config("vehicle_fleet")
        pop, manifest = loader.download(config)
        table = pop.primary_table

        assert isinstance(table, pa.Table)
        assert table.num_rows > 1000
        assert table.schema.equals(loader.schema())

        # The SDES publishes 40.0 million cars on 1 January 2026, 8.4 % of them owned by professionals:
        # https://www.statistiques.developpement-durable.gouv.fr/40-millions-de-voitures-en-circulation-en-france-au-1er-janvier-2026
        cars = pc.sum(table.column("fleet_count_2026")).as_py()
        assert cars == pytest.approx(40.0e6 * (1 - 0.084), rel=0.005)

        by_fuel = {row["fuel_type"]: row["fleet_count_2026_sum"] for row in (
            table.group_by("fuel_type").aggregate([("fleet_count_2026", "sum")]).to_pylist()
        )}
        assert by_fuel["Diesel"] > by_fuel["Essence"] > by_fuel["Electrique"] > 0
