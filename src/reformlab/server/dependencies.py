# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Dependency injection for FastAPI route handlers.

Provides global singletons for the result cache, result store, and computation adapter.
"""

from __future__ import annotations

import logging
import os
from collections import OrderedDict
from pathlib import Path
from typing import TYPE_CHECKING

from fastapi import HTTPException

if TYPE_CHECKING:
    from reformlab.computation.adapter import ComputationAdapter
    from reformlab.interfaces.result import SimulationResult
    from reformlab.server.population_resolver import PopulationResolver
    from reformlab.server.result_store import ResultStore
    from reformlab.templates.portfolios import PolicySetStore

logger = logging.getLogger(__name__)


class ResultCache:
    """In-memory LRU cache for SimulationResult objects."""

    def __init__(self, max_size: int = 10) -> None:
        self._cache: OrderedDict[str, SimulationResult] = OrderedDict()
        self._max_size = max_size

    def store(self, run_id: str, result: SimulationResult) -> None:
        if run_id not in self._cache and len(self._cache) >= self._max_size:
            self._cache.popitem(last=False)  # Evict oldest
        self._cache[run_id] = result

    def get(self, run_id: str) -> SimulationResult | None:
        result = self._cache.get(run_id)
        if result is not None:
            self._cache.move_to_end(run_id)  # Mark as recently used
        return result

    def delete(self, run_id: str) -> None:
        """Remove a result from the cache if present."""
        self._cache.pop(run_id, None)

    def get_or_load(
        self, run_id: str, store: ResultStore
    ) -> SimulationResult | None:
        """Return cached result or load from disk on cache miss.

        Checks cache first. On miss, calls store.load_from_disk(), stores the
        result in cache, and returns it. Returns None only if neither cache
        nor disk has data.

        Args:
            run_id: Unique run identifier.
            store: ResultStore to load from on cache miss.

        Returns:
            SimulationResult if available, None otherwise.
        """
        result = self.get(run_id)
        if result is not None:
            return result
        disk_result = store.load_from_disk(run_id)
        if disk_result is not None:
            logger.info("event=cache_miss_disk_load run_id=%s", run_id)
            self.store(run_id, disk_result)
        else:
            logger.debug("event=disk_load_miss run_id=%s", run_id)
        return disk_result


# Global singletons
_result_cache = ResultCache(max_size=10)
_adapter: ComputationAdapter | None = None
_result_store: ResultStore | None = None
_population_resolver: PopulationResolver | None = None


def get_result_cache() -> ResultCache:
    """Return the global result cache."""
    return _result_cache


def get_result_store() -> ResultStore:
    """Return the global result store (lazy-initialized)."""
    global _result_store  # noqa: PLW0603
    if _result_store is None:
        from reformlab.server.result_store import ResultStore

        _result_store = ResultStore()
    return _result_store


def get_policy_sets() -> PolicySetStore:
    """Return the store of the policy sets saved by the user."""
    from reformlab.templates.portfolios import PolicySetStore

    return PolicySetStore()


def get_population_resolver() -> PopulationResolver:
    """Return the global population resolver (lazy-initialized).

    Reads directory paths from environment variables:
    - ``REFORMLAB_DATA_DIR`` (default: ``data``) — bundled populations
    - ``REFORMLAB_UPLOADED_POPULATIONS_DIR`` (default: ``~/.reformlab/uploaded-populations``)
    """
    global _population_resolver  # noqa: PLW0603
    if _population_resolver is None:
        from reformlab.server.population_resolver import PopulationResolver

        data_dir = Path(os.environ.get("REFORMLAB_DATA_DIR", "data")) / "populations"
        uploaded_dir = Path(
            os.environ.get(
                "REFORMLAB_UPLOADED_POPULATIONS_DIR",
                "~/.reformlab/uploaded-populations",
            )
        ).expanduser()
        _population_resolver = PopulationResolver(data_dir, uploaded_dir)
    return _population_resolver


def get_adapter() -> ComputationAdapter:
    """Return the global computation adapter (lazy-initialized)."""
    global _adapter  # noqa: PLW0603
    if _adapter is None:
        _adapter = _create_adapter()
    return _adapter


def _create_adapter() -> ComputationAdapter:
    """Create OpenFisca with the French law.

    Raises:
        HTTPException: 503 when it cannot start. A mock would answer with made-up figures that
            look like results.
    """
    from reformlab.interfaces.api import create_adapter

    try:
        return create_adapter()
    except Exception as exc:
        logger.exception("event=adapter_unavailable")
        raise HTTPException(
            status_code=503,
            detail={
                "what": "No computation engine",
                "why": f"OpenFisca cannot start: {exc}",
                "fix": "Install OpenFisca on the server: uv sync --extra server --extra openfisca",
            },
        ) from exc
