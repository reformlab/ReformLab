# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""A change at the publisher is not reported as a failure of the network."""

from __future__ import annotations

import http.client
import io
import json
import urllib.error
from email.message import Message
from unittest.mock import patch

import pytest

from reformlab.population.loaders.cache import SourceCache
from reformlab.population.loaders.errors import DataSourceValidationError
from reformlab.population.loaders.http_download import download_file
from reformlab.population.loaders.sdes import get_sdes_loader, make_sdes_config

_URL = "https://example.org/cars.csv"

# What the server of the SDES answered on 30 December 2026 to a request for a column that does not exist
_SDES_REFUSAL = {
    "code": 400,
    "message": "Erreur de validation",
    "errors": [
        'Le champ "columns" ne doit comporter que des colonnes autorisées COMMUNE_CODE, COMMUNE_NOM, '
        "ENERGIE, CRIT_AIR, STATUT_UTILISATEUR, GROUPE, CATEGORIE, PARC_2017, PARC_2026"
    ],
}


def _answers(code: int, body: bytes, reason: str = "Bad Request") -> urllib.error.HTTPError:
    return urllib.error.HTTPError(_URL, code, reason, Message(), io.BytesIO(body))


def _error(code: int, body: bytes, reason: str, columns: tuple[str, ...] = ()) -> DataSourceValidationError:
    with (
        patch("urllib.request.urlopen", side_effect=_answers(code, body, reason)),
        pytest.raises(DataSourceValidationError) as error,
    ):
        download_file(_URL, source="sdes/cars", columns=columns)
    return error.value


def test_a_column_that_the_server_no_longer_knows_is_named() -> None:
    error = _error(400, json.dumps(_SDES_REFUSAL).encode(), "Bad Request", ("COMMUNE_CODE", "CARBURANT"))
    assert error.summary == "The publisher changed the format of the file"
    assert error.reason.startswith("sdes/cars has no column 'CARBURANT'. The publisher answers: Erreur")
    assert "ENERGIE" in error.reason


def test_an_edition_that_does_not_exist_is_not_a_network_failure() -> None:
    body = json.dumps({"code": 404, "message": "Le millésime 2031-01 n'existe pas"}).encode()
    error = _error(404, body, "Not Found", ("COMMUNE_CODE", "CARBURANT"))
    assert error.summary == "The publisher no longer serves this file at its address"
    assert error.reason == (
        "sdes/cars: HTTP 404 Not Found. The publisher answers: Le millésime 2031-01 n'existe pas"
    )


def test_an_answer_that_names_a_column_without_listing_them_accuses_no_other() -> None:
    body = json.dumps({"code": 400, "message": "Le tri sur PARC_2026 est refusé"}).encode()
    error = _error(400, body, "Bad Request", ("COMMUNE_CODE", "CARBURANT", "PARC_2026"))
    assert error.summary == "The publisher no longer serves this file at its address"
    assert "has no column" not in error.reason


def test_an_answer_cut_off_is_left_out() -> None:
    cut = _answers(400, b"")
    with (
        patch.object(cut, "read", side_effect=http.client.IncompleteRead(b"{")),
        patch("urllib.request.urlopen", side_effect=cut),
        pytest.raises(DataSourceValidationError) as error,
    ):
        download_file(_URL, source="sdes/cars")
    assert error.value.reason == "sdes/cars: HTTP 400 Bad Request"


@pytest.mark.parametrize("body", [b"", b"<html>Not here</html>", b"[1]", b'{"errors": 3}'])
def test_an_answer_without_a_usable_message_is_left_out(body: bytes) -> None:
    assert _error(404, body, "Not Found").reason == "sdes/cars: HTTP 404 Not Found"


@pytest.mark.parametrize("failure", [_answers(503, b"", "Busy"), urllib.error.URLError("no"), TimeoutError()])
def test_a_failure_that_may_pass_stays_a_network_failure(failure: Exception) -> None:
    with (
        patch("urllib.request.urlopen", side_effect=failure),
        pytest.raises(OSError, match="Failed to download sdes/cars"),
    ):
        download_file(_URL, source="sdes/cars")


def test_an_older_copy_does_not_hide_a_change_at_the_publisher(
    source_cache: SourceCache, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The older copy is used when the network fails, and only then."""
    loader = get_sdes_loader("vehicle_fleet", cache=source_cache)
    config = make_sdes_config("vehicle_fleet")
    source_cache.put(config, loader.schema().empty_table())
    monkeypatch.setattr(source_cache, "cache_key", lambda _config: "next-month")

    with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("refused")):
        loader.download(config)
    refusal = json.dumps(_SDES_REFUSAL).encode()
    with (
        patch("urllib.request.urlopen", side_effect=_answers(400, refusal)),
        pytest.raises(DataSourceValidationError, match="has no column 'CARBURANT'"),
    ):
        loader.download(config)
