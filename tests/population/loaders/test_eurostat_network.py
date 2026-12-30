# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Network integration tests for the Eurostat data source loader.

These tests download real data from Eurostat SDMX API and validate
schema and basic structure. They are excluded from CI by default
(require ``pytest -m network``).

Implements Story 11.3 (Implement Eurostat, ADEME, SDES data source loaders).
"""

from __future__ import annotations

import pyarrow as pa
import pytest

from reformlab.population.loaders.cache import SourceCache
from reformlab.population.loaders.eurostat import (
    get_eurostat_loader,
    make_eurostat_config,
)


@pytest.mark.network()
class TestEurostatNetworkDownload:
    """Real network downloads from Eurostat SDMX API."""

    def test_ilc_di01_download(self, source_cache: SourceCache) -> None:
        """Download ilc_di01 (income distribution, ~900 KB compressed)."""
        loader = get_eurostat_loader("ilc_di01", cache=source_cache)
        config = make_eurostat_config("ilc_di01")
        pop, manifest = loader.download(config)
        table = pop.primary_table

        assert isinstance(table, pa.Table)
        assert table.num_rows > 100
        assert table.schema.equals(loader.schema())

        # France 2021: Eurostat gives 24.2 % of income to the top tenth, and a median of 22 732 euros
        france = {
            (row["quantile"], row["indicator"]): row["value"]
            for row in table.to_pylist()
            if (row["country"], row["time_period"], row["currency"]) == ("FR", "2021", "EUR")
        }
        tenths = [france[(f"D{i}", "SHARE")] for i in range(1, 11)]
        assert sum(tenths) == pytest.approx(100, abs=0.6)
        assert tenths[9] == pytest.approx(24.2, abs=0.5)
        assert france[("D5", "TC")] == pytest.approx(22_732, rel=0.02)

    def test_nrg_d_hhq_download(self, source_cache: SourceCache) -> None:
        """Download nrg_d_hhq (household energy consumption)."""
        loader = get_eurostat_loader("nrg_d_hhq", cache=source_cache)
        config = make_eurostat_config("nrg_d_hhq")
        pop, manifest = loader.download(config)
        table = pop.primary_table

        assert isinstance(table, pa.Table)
        assert table.num_rows > 60_000
        assert table.schema.equals(loader.schema())

        # French households, 2022, terajoules: 1 583 784 of energy, 400 891 of it natural gas
        # https://ec.europa.eu/eurostat/databrowser/view/nrg_d_hhq/default/table
        france = {
            row["energy_product"]: row["value"]
            for row in table.to_pylist()
            if (row["country"], row["time_period"], row["unit"], row["energy_balance"])
            == ("FR", "2022", "TJ", "FC_OTH_HH_E")
        }
        assert france["TOTAL"] == pytest.approx(1_583_784, rel=0.02)
        assert france["G3000"] == pytest.approx(400_891, rel=0.02)
