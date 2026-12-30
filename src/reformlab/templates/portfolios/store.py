# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Policy sets saved by the user, as files.

Each set has a folder::

    {name}/metadata.yaml               its versions, and which one is the latest
    {name}/versions/{version_id}.yaml  a version: never modified, its name is a hash of its content
    {name}/metadata.json               what only the screen uses, such as groups of parameters
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from reformlab.templates.exceptions import PolicyError, PolicySetNotFoundError
from reformlab.templates.loader import read_yaml
from reformlab.templates.portfolios.composition import portfolio_from_dict, portfolio_to_dict
from reformlab.templates.portfolios.portfolio import PolicyPortfolio

logger = logging.getLogger(__name__)

# Older versions of ReformLab also saved single scenarios in this folder.
_KIND = {"_registry_type": "portfolio"}


class PolicySetStore:
    """Saves policy sets by name. Saving again under a name keeps the previous versions."""

    def __init__(self, path: Path | None = None) -> None:
        """Use ``path``, else the variable REFORMLAB_REGISTRY_PATH, else ~/.reformlab/registry."""
        default = os.environ.get("REFORMLAB_REGISTRY_PATH") or Path.home() / ".reformlab" / "registry"
        self.path = Path(path or default)

    def names(self) -> list[str]:
        """Return the names of the saved sets, in alphabetical order."""
        folders = self.path.iterdir() if self.path.exists() else ()
        return sorted(folder.name for folder in folders if _is_set(folder))

    def is_free(self, name: str) -> bool:
        """Tell whether a new set can take this name."""
        return not self._folder(name).exists()

    def save(self, policy_set: PolicyPortfolio, name: str, screen: dict[str, Any] | None = None) -> str:
        """Save a set, with what only the screen uses. Return its version, the same for the same set."""
        folder = self._folder(name)
        if folder.exists() and not _is_set(folder):
            raise PolicyError(
                summary=f"Cannot save the policy set '{name}'",
                reason="this name is used by something else",
                fix="Choose another name",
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

        if screen:
            _write(folder / "metadata.json", json.dumps(screen, indent=2))
        else:
            (folder / "metadata.json").unlink(missing_ok=True)
        return version_id

    def get(self, name: str) -> PolicyPortfolio:
        """Return the latest version of a set."""
        version_id = self.latest_version(name)
        content = read_yaml(self._folder(name) / "versions" / f"{version_id}.yaml")
        if _version_id(content) != version_id:
            raise PolicyError(
                summary=f"The policy set '{name}' was modified outside ReformLab",
                reason=f"its file is no longer the version '{version_id}' that was saved",
                fix="Restore this file, or delete the policy set and compose it again",
            )
        return portfolio_from_dict(content)

    def latest_version(self, name: str) -> str:
        """Return the identifier of the latest version of a set."""
        folder = self._folder(name)
        if not _is_set(folder):
            raise PolicySetNotFoundError(
                summary=f"Policy set '{name}' not found",
                reason="it was deleted, or never saved",
                fix="Choose a policy set of the list",
            )
        return str(read_yaml(folder / "metadata.yaml").get("latest_version"))

    def screen(self, name: str) -> dict[str, Any]:
        """Return what only the screen uses, empty when there is nothing or it cannot be read."""
        try:
            data = json.loads((self._folder(name) / "metadata.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as exc:
            logger.warning("event=policy_set_screen_unreadable name=%s error=%s", name, exc)
            return {}
        return data if isinstance(data, dict) else {}

    def delete(self, name: str) -> None:
        """Delete a set and all its versions."""
        self.latest_version(name)  # raises when there is no such set
        shutil.rmtree(self._folder(name))

    def _folder(self, name: str) -> Path:
        """Return the folder of a set, which can only be directly in the store."""
        if not name.strip(" .") or name != name.strip() or "/" in name or "\\" in name or "\0" in name:
            raise PolicyError(
                summary=f"'{name}' cannot be the name of a policy set",
                reason="it is empty, or has a slash, a backslash or spaces around it",
                fix="Use letters, digits and hyphens",
            )
        return self.path / name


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
