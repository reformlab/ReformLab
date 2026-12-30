# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Downloads a public file, and tells a failure of the network from a change at the publisher."""

from __future__ import annotations

import http.client
import json
import re
import urllib.error
import urllib.request

from reformlab.population.loaders.errors import DataSourceValidationError

_NETWORK_ERRORS: tuple[type[Exception], ...] = (urllib.error.URLError, OSError, http.client.HTTPException)

# Answers that trying again does not change: the address or one of its parameters is no longer right.
_REQUEST_NO_LONGER_VALID = (400, 404, 410, 422)

_TIMEOUT_SECONDS = 300


def download_file(url: str, *, source: str, columns: tuple[str, ...] = ()) -> bytes:
    """Return the content of ``url``.

    A failure of the network is an ``OSError``, for which ``CachedLoader`` can use an older copy. A
    request that the publisher refuses is a ``DataSourceValidationError`` with the publisher's answer.
    ``columns`` are the column names that the address asks for: an answer that lists the columns
    allowed, so holds at least half of them, gives the names of those that are gone.
    """
    try:
        with urllib.request.urlopen(url, timeout=_TIMEOUT_SECONDS) as response:  # noqa: S310
            content: bytes = response.read()
            return content
    except urllib.error.HTTPError as exc:
        if exc.code in _REQUEST_NO_LONGER_VALID:
            raise _refused(exc, source, columns) from exc
        raise OSError(f"Failed to download {source} from {url}: {exc}") from exc
    except _NETWORK_ERRORS as exc:
        raise OSError(f"Failed to download {source} from {url}: {exc}") from exc


def _refused(exc: urllib.error.HTTPError, source: str, columns: tuple[str, ...]) -> DataSourceValidationError:
    answer = _answer(exc)
    words = set(re.findall(r"\w+", answer))
    missing = [name for name in columns if name not in words]
    if missing and 2 * len(missing) <= len(columns):
        return DataSourceValidationError(
            summary="The publisher changed the format of the file",
            reason=f"{source} has no column {', '.join(repr(name) for name in missing)}. "
            f"The publisher answers: {answer}",
            fix="Update the column names of this dataset in reformlab/population/loaders",
        )
    reason = f"{source}: HTTP {exc.code} {exc.reason}"
    return DataSourceValidationError(
        summary="The publisher no longer serves this file at its address",
        reason=f"{reason}. The publisher answers: {answer}" if answer else reason,
        fix="Look for the new address or edition on the publisher's site, then update this dataset in "
        "reformlab/population/loaders",
    )


def _answer(exc: urllib.error.HTTPError) -> str:
    """Return the text of an error answer, without the page around it: only JSON is read."""
    try:
        body = json.loads(exc.read())
    except (OSError, http.client.HTTPException, ValueError):
        return ""
    if not isinstance(body, dict):
        return ""
    errors = body.get("errors")
    parts = [body.get("message"), *(errors if isinstance(errors, list) else [])]
    return " ".join(part for part in parts if isinstance(part, str))[:1000]
