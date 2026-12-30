# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Network integration tests for the INSEE data source loader.

These tests hit real INSEE servers and are excluded from CI by default.
Run with: ``uv run pytest -m network tests/population/loaders/test_insee_network.py``

Implements Story 11.2 (Implement INSEE data source loader).
"""

from __future__ import annotations

import statistics
from pathlib import Path

import pytest

from reformlab.population.loaders.cache import SourceCache
from reformlab.population.loaders.insee import get_insee_loader, make_insee_config


@pytest.mark.network
class TestINSEELoaderRealDownload:
    """Integration tests that download real INSEE data."""

    def test_filosofi_commune_real_download(self, tmp_path: Path) -> None:
        """Given a real INSEE URL, when downloaded, then returns valid table."""
        cache = SourceCache(cache_root=tmp_path / "cache")
        loader = get_insee_loader("filosofi_2021_commune", cache=cache)
        config = make_insee_config("filosofi_2021_commune")

        pop, manifest = loader.download(config)
        table = pop.primary_table

        # Filosofi commune-level should have thousands of communes
        assert table.num_rows > 30000
        assert table.schema.equals(loader.schema())

        # Median standard of living in Paris in 2021: https://www.insee.fr/fr/statistiques/7752770
        rows = {row["commune_code"]: row for row in table.to_pylist()}
        assert rows["75056"]["median_income"] == 29_730
        # Paris, Lyon and Marseille are there as a whole and by arrondissement
        households = {code: row["nb_fiscal_households"] or 0 for code, row in rows.items()}
        for city, arrondissements in (("75056", "751"), ("69123", "6938"), ("13055", "132")):
            parts = [code for code in households if code.startswith(arrondissements)]
            assert len(parts) in (20, 9, 16)
            assert sum(households.pop(code) for code in parts) == households[city]
        # INSEE counts 28 762 184 households in the departments (FILO2021_DISP_DEP.csv,
        # https://www.insee.fr/fr/statistiques/7756855); it hides those of the smallest municipalities.
        assert 0.99 * 28_762_184 < sum(households.values()) <= 28_762_184

    @pytest.mark.parametrize(
        ("dataset_id", "median", "usual_first_decile"),
        [
            # Computed from the files themselves, not published: they show that the two are not mixed up.
            # Benefits raise the lowest incomes: the first decile is higher once they are counted.
            ("filosofi_2021_iris_declared", "median_declared_income", 7_330),
            ("filosofi_2021_iris_disposable", "median_disposable_income", 11_770),
        ],
    )
    def test_filosofi_iris_real_download(
        self, tmp_path: Path, dataset_id: str, median: str, usual_first_decile: int
    ) -> None:
        loader = get_insee_loader(dataset_id, cache=SourceCache(cache_root=tmp_path / "cache"))
        pop, _manifest = loader.download(make_insee_config(dataset_id))
        table = pop.primary_table

        assert table.num_rows > 15_000
        assert table.schema.equals(loader.schema())
        known = [row for row in table.to_pylist() if row["decile_1"] is not None]
        assert len(known) > 10_000
        assert all(row["decile_1"] < row[median] < row["decile_9"] for row in known)
        assert statistics.median(row["decile_1"] for row in known) == usual_first_decile
