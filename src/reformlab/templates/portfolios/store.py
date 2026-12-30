# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Policy sets saved by the user, as files.

Each set has a folder::

    {name}/metadata.yaml               its versions, and which one is the latest
    {name}/versions/{version_id}.yaml  a version: never modified, its name is a hash of its content
"""

from __future__ import annotations

import hashlib
import logging
import os
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import unquote

import yaml

from reformlab.templates.exceptions import PolicyError, PolicySetNotFoundError
from reformlab.templates.loader import read_yaml
from reformlab.templates.portfolios.composition import portfolio_from_dict, portfolio_to_dict
from reformlab.templates.portfolios.portfolio import PolicyPortfolio
from reformlab.text import Text

logger = logging.getLogger(__name__)

# Older versions of ReformLab also saved single scenarios in this folder.
_KIND = {"_registry_type": "portfolio"}
_LONGEST_NAME = 60  # a name of a folder has 255 bytes at most, and a letter up to 4


class PolicySetStore:
    """Saves policy sets by name. Saving again under a name keeps the previous versions."""

    def __init__(self, path: Path | None = None) -> None:
        """Use ``path``, else the variable REFORMLAB_REGISTRY_PATH, else ~/.reformlab/registry."""
        default = os.environ.get("REFORMLAB_REGISTRY_PATH") or Path.home() / ".reformlab" / "registry"
        self.path = Path(path or default)

    def names(self) -> list[str]:
        """Return the names of the saved sets, in alphabetical order."""
        folders = self.path.iterdir() if self.path.exists() else ()
        return sorted(unquote(folder.name) for folder in folders if _is_set(folder))

    def is_free(self, name: str) -> bool:
        """Tell whether a new set can take this name."""
        return not self._folder(name).exists()

    def save(self, policy_set: PolicyPortfolio, name: str) -> str:
        """Save a set. Return its version, the same for the same set."""
        folder = self._folder(name)
        if folder.exists() and not _is_set(folder):
            raise PolicyError(
                Text(
                    f"Cannot save the policy set '{name}'",
                    f"Les politiques ne peuvent pas être enregistrées sous le nom « {name} »",
                ),
                Text("This name is used by something else", "Ce nom est pris par autre chose"),
                Text("Choose another name", "Choisissez un autre nom"),
            )
        # A browser sends 1 where a file gives back 1.0: the version must not depend on it.
        policy_set = portfolio_from_dict(portfolio_to_dict(policy_set))
        content = {**portfolio_to_dict(policy_set), **_KIND}
        version_id = _version_id(content)
        version_file = folder / "versions" / f"{version_id}.yaml"
        if not version_file.exists():
            version_file.parent.mkdir(parents=True, exist_ok=True)
            _write(version_file, yaml.safe_dump(content, sort_keys=False))

        now = datetime.now(timezone.utc).isoformat()
        index = folder / "metadata.yaml"
        new: dict[str, Any] = {"name": name, "created": now, **_KIND, "versions": []}
        metadata = read_yaml(index) if index.exists() else new
        if metadata.get("latest_version") != version_id:
            metadata["versions"].append(
                {"version_id": version_id, "timestamp": now, "parent_version": metadata.get("latest_version")}
            )
            _write(index, yaml.safe_dump({**metadata, "latest_version": version_id}, sort_keys=False))
        return version_id

    def get(self, name: str) -> PolicyPortfolio:
        """Return the latest version of a set."""
        version_id = self.latest_version(name)
        content = read_yaml(self._folder(name) / "versions" / f"{version_id}.yaml")
        if _version_id(content) != version_id:
            raise PolicyError(
                Text(
                    f"The policy set '{name}' was modified outside ReformLab",
                    f"Les politiques enregistrées sous le nom « {name} » ont été modifiées hors de ReformLab",
                ),
                Text(
                    f"Its file is no longer the version '{version_id}' that was saved",
                    f"Le fichier n'est plus la version « {version_id} » qui a été enregistrée",
                ),
                Text(
                    "Restore this file, or delete the policy set and compose it again",
                    "Rétablissez ce fichier, ou supprimez ces politiques et composez-les de nouveau",
                ),
            )
        return portfolio_from_dict(content)

    def latest_version(self, name: str) -> str:
        """Return the identifier of the latest version of a set."""
        folder = self._folder(name)
        if not _is_set(folder):
            raise PolicySetNotFoundError(name)
        return str(read_yaml(folder / "metadata.yaml").get("latest_version"))

    def delete(self, name: str) -> None:
        """Delete a set and all its versions."""
        self.latest_version(name)  # raises when there is no such set
        shutil.rmtree(self._folder(name))

    def _folder(self, name: str) -> Path:
        """Return the folder of a set, which can only be directly in the store."""
        wrong = set(name) & {"\\", "\0"}
        if wrong or not name.strip(" .") or name != name.strip() or len(name) > _LONGEST_NAME:
            raise PolicyError(
                Text(
                    f"'{name}' cannot be the name of a policy set",
                    f"Des politiques ne peuvent pas être enregistrées sous le nom « {name} »",
                ),
                Text(
                    "It is empty or too long, or has a backslash or spaces around it",
                    "Il est vide ou trop long, ou il a une barre oblique inversée ou des espaces au début "
                    "ou à la fin",
                ),
                Text(
                    f"Use letters, digits and spaces, {_LONGEST_NAME} characters at most",
                    f"Utilisez des lettres, des chiffres et des espaces, {_LONGEST_NAME} caractères au plus",
                ),
            )
        return self.path / name.replace("%", "%25").replace("/", "%2F")  # "100 EUR/t" is one folder


def _is_set(folder: Path) -> bool:
    """Tell whether a folder holds a policy set."""
    try:
        return read_yaml(folder / "metadata.yaml").get("_registry_type") == "portfolio"
    except PolicyError:
        return False


def _version_id(content: dict[str, Any]) -> str:
    return hashlib.sha256(yaml.dump(content, sort_keys=True).encode("utf-8")).hexdigest()[:12]


def _write(path: Path, text: str) -> None:
    """Write a file in one go: a crash leaves the previous one."""
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=".tmp_")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as file:
            file.write(text)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
