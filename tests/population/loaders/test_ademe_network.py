# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Network integration tests for the ADEME data source loader.

These tests download real data from data.gouv.fr and validate
schema and basic structure. They are excluded from CI by default
(require ``pytest -m network``).

Implements Story 11.3 (Implement Eurostat, ADEME, SDES data source loaders).
"""

from __future__ import annotations

import pyarrow as pa
import pytest

from reformlab.population.loaders.ademe import (
    get_ademe_loader,
    make_ademe_config,
)
from reformlab.population.loaders.cache import SourceCache


@pytest.mark.network()
class TestADEMENetworkDownload:
    """Real network downloads from data.gouv.fr."""

    def test_base_carbone_download(self, source_cache: SourceCache) -> None:
        """Download Base Carbone (~10 MB)."""
        loader = get_ademe_loader("base_carbone", cache=source_cache)
        config = make_ademe_config("base_carbone")
        pop, manifest = loader.download(config)
        table = pop.primary_table

        assert isinstance(table, pa.Table)
        assert table.num_rows > 1000
        assert table.schema.equals(loader.schema())

        # Petrol at the pump: 2.69 kgCO2e per litre, extraction and refining included
        petrol = [
            row
            for row in table.to_pylist()
            if row["element_id"] == 25763 and row["line_type"] == "El\xe9ment"
        ]
        assert len(petrol) == 1
        assert petrol[0]["unit_fr"] == "kgCO2e/litre"
        assert petrol[0]["total_co2e"] == pytest.approx(2.69, rel=0.05)
        gases = ("co2_fossil", "ch4_fossil", "ch4_biogenic", "n2o", "other_ghg")
        assert sum(petrol[0][gas] for gas in gases) == pytest.approx(petrol[0]["total_co2e"], rel=0.01)

        # Verify manifest provenance
        assert manifest.row_count == table.num_rows
        assert manifest.content_hash
