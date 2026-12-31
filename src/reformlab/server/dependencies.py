# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Dependency injection for FastAPI route handlers.

Provides global singletons for the result cache, result store, and computation adapter.
"""

from __future__ import annotations

import logging
import os
import threading
from collections import OrderedDict
from pathlib import Path
from typing import TYPE_CHECKING

from reformlab.server.result_store import ResultNotFound, ResultStoreError
from reformlab.text import Refusal, Text

if TYPE_CHECKING:
    from reformlab.computation.adapter import ComputationAdapter
    from reformlab.computation.openfisca_api_adapter import OpenFiscaApiAdapter
    from reformlab.interfaces.result import SimulationResult
    from reformlab.population.library import PopulationLibrary
    from reformlab.server.result_store import ResultMetadata, ResultStore
    from reformlab.templates.portfolios import PolicySetStore

logger = logging.getLogger(__name__)


class ResultCache:
    """The runs read last, in memory. Several requests read it at the same time.

    When they take more than ``max_bytes`` together, those not read for the longest time leave: 200,000
    households over five years take 130 MB, and are read again from the disk in a fraction of a second. The
    last one always stays.
    """

    def __init__(self, max_bytes: int = 500_000_000) -> None:
        self._cache: OrderedDict[str, SimulationResult] = OrderedDict()
        self._max_bytes = max_bytes
        self._lock = threading.Lock()

    def store(self, run_id: str, result: SimulationResult) -> None:
        with self._lock:
            self._cache[run_id] = result
            self._cache.move_to_end(run_id)
            while len(self._cache) > 1 and sum(map(_bytes_of, self._cache.values())) > self._max_bytes:
                self._cache.popitem(last=False)

    def get(self, run_id: str) -> SimulationResult | None:
        with self._lock:
            result = self._cache.get(run_id)
            if result is not None:
                self._cache.move_to_end(run_id)  # Mark as recently used
            return result

    def has_results(self, run_id: str) -> bool:
        result = self.get(run_id)
        return result is not None and result.kept is not None

    def delete(self, run_id: str) -> None:
        """Remove a result from the cache if present."""
        with self._lock:
            self._cache.pop(run_id, None)

    def get_or_load(self, run_id: str, store: ResultStore) -> SimulationResult | None:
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


def _bytes_of(result: SimulationResult) -> int:
    panel = 0 if result.panel_output is None else result.panel_output.table.nbytes
    return panel + (0 if result.groups is None else result.groups.nbytes)


def metadata_of(run_id: str, store: ResultStore) -> ResultMetadata:
    """Return what is stored about a run, or answer 404, or 409 when it cannot be read."""
    try:
        return store.get_metadata(run_id)
    except ResultNotFound as exc:
        raise no_run(run_id) from exc
    except ResultStoreError as exc:
        raise unreadable() from exc


def unreadable() -> Refusal:
    """Say that what is stored about a run makes no sense for this version."""
    from reformlab.interfaces.errors import RUN_AGAIN

    return Refusal(
        Text(
            "The results of this run cannot be used",
            "Les résultats de cette simulation ne peuvent pas être utilisés",
        ),
        Text(
            "Its files are damaged, or an older version of ReformLab made them",
            "Ses fichiers sont abîmés, ou faits par une version plus ancienne de ReformLab",
        ),
        RUN_AGAIN,
        status_code=409,
    )


def no_run(run_id: str) -> Refusal:
    """Say that no saved run has this identifier."""
    return Refusal(
        Text(f"There is no run '{run_id}'", f"Il n'y a pas de simulation « {run_id} »"),
        Text(
            "It was deleted, or this server never had it",
            "Elle a été supprimée, ou ce serveur ne l'a jamais eue",
        ),
        Text("Choose another run in the list", "Choisissez une autre simulation dans la liste"),
        status_code=404,
    )


def result_of(run_id: str, cache: ResultCache, store: ResultStore) -> SimulationResult:
    """Return the results of a run, or answer 409 when it has none, or when an older version saved them."""
    from reformlab.interfaces.errors import RUN_AGAIN
    from reformlab.server.result_store import VERSION
    from reformlab.templates.household_policies import POLICIES

    metadata = metadata_of(run_id, store)
    if metadata.version != VERSION:
        raise Refusal(
            Text(
                "The results of this run cannot be used",
                "Les résultats de cette simulation ne peuvent pas être utilisés",
            ),
            Text(
                "It was made with an older version of ReformLab",
                "Elle a été faite avec une version plus ancienne de ReformLab",
            ),
            RUN_AGAIN,
            status_code=409,
        )
    try:
        known = {policy["policy_type"] for policy in metadata.policies} <= POLICIES.keys()
    except (TypeError, KeyError):  # a damaged record
        known = False
    if not known:  # such as a type of policy that this version no longer has
        raise unreadable()
    result = cache.get_or_load(run_id, store)
    if result is None or result.kept is None:
        raise Refusal(
            Text(
                f"The results of run '{run_id}' cannot be read",
                f"Les résultats de la simulation « {run_id} » ne peuvent pas être lus",
            ),
            Text(
                "This run failed, or its rows are no longer stored",
                "Cette simulation a échoué, ou ses lignes ne sont plus conservées",
            ),
            Text(
                "Run the simulation again, or choose another one",
                "Relancez la simulation, ou choisissez-en une autre",
            ),
            status_code=409,
        )
    return result


# Global singletons
_result_cache = ResultCache()
_adapter: ComputationAdapter | None = None
_result_store: ResultStore | None = None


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


def get_population_library() -> PopulationLibrary:
    """Return the shipped populations (``REFORMLAB_DATA_DIR``) and those that users uploaded."""
    from reformlab.population.library import PopulationLibrary

    uploaded = os.environ.get("REFORMLAB_UPLOADED_POPULATIONS_DIR", "~/.reformlab/uploaded-populations")
    return PopulationLibrary(
        shipped=Path(os.environ.get("REFORMLAB_DATA_DIR", "data")) / "populations",
        uploaded=Path(uploaded).expanduser(),
    )


def get_adapter() -> ComputationAdapter:
    """Return the global computation adapter (lazy-initialized)."""
    global _adapter  # noqa: PLW0603
    if _adapter is None:
        _adapter = _create_adapter()
    return _adapter


def get_openfisca() -> OpenFiscaApiAdapter:
    """Return the same engine, for what only OpenFisca computes."""
    from reformlab.computation.openfisca_api_adapter import OpenFiscaApiAdapter

    adapter = get_adapter()
    assert isinstance(adapter, OpenFiscaApiAdapter)
    return adapter


def _create_adapter() -> ComputationAdapter:
    """Create OpenFisca with the French law.

    Raises:
        Refusal: 503 when it cannot start. A mock would answer with made-up figures that
            look like results.
    """
    from reformlab.interfaces.api import create_adapter

    try:
        return create_adapter()
    except Exception as exc:
        logger.exception("event=adapter_unavailable")
        raise Refusal(
            Text("No computation engine", "Pas de moteur de calcul"),
            Text(f"OpenFisca cannot start: {exc}", f"OpenFisca ne démarre pas : {exc}"),
            Text(
                "Install OpenFisca on the server: uv sync --extra server --extra openfisca",
                "Installez OpenFisca sur le serveur : uv sync --extra server --extra openfisca",
            ),
            status_code=503,
        ) from exc
