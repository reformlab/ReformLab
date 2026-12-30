# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The values behind what households buy: what is observed, how buyers react, what comes next.

All of them are in the ``investment.json`` file of a population, each with its source, and with
a range when it is an assumption. The code holds no value of its own. A population without this
file has no investment decisions.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np

CALIBRATION_FILE = "investment.json"
TENTHS = 10

# What each value is for. Only ``chosen`` calibrates the logit model: it sets its constants.
ROLES = {
    "owned": "What households own, and how much of it they replace each year",
    "chosen": "What buyers chose: the model is calibrated on these shares",
    "reaction": "How buyers react to a cost: from studies, because the shares above do not say it",
    "tax": "What the tax adds to the cost of a car or of heating",
    "later": "What comes after the last year observed",
}


@dataclass(frozen=True)
class Calibration:
    """The documented values of a population, and what follows from them.

    Attributes:
        base_year: Year of the energy use written in the population.
        first_year: First year that can be simulated.
        parameters: One entry per value: name, role, label, unit, value, source, and the
            assumption made when the source does not measure exactly that.
        variants: Documented changes of some values, each with its source.
        assumptions: What the model leaves out, in plain words.
    """

    base_year: int
    first_year: int
    parameters: tuple[dict[str, Any], ...]
    variants: tuple[dict[str, Any], ...]
    assumptions: tuple[str, ...]

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Calibration:
        """Read the content of an ``investment.json`` file, or of a manifest.

        Raises:
            ValueError: If a value has no source, or if an entry is missing or unknown.
        """
        try:
            calibration = cls(
                base_year=int(data["base_year"]),
                first_year=int(data["first_year"]),
                parameters=tuple(dict(entry) for entry in data["parameters"]),
                variants=tuple(dict(entry) for entry in data["variants"]),
                assumptions=tuple(data["assumptions"]),
            )
            names = {str(entry["name"]) for entry in calibration.parameters}
            for entry in (*calibration.parameters, *calibration.variants):
                if not str(entry["source"]).strip():
                    raise ValueError(f"{entry['name']!r} has no source")
            if unknown := {str(entry["role"]) for entry in calibration.parameters} - set(ROLES):
                raise ValueError(f"unknown role {sorted(unknown)}")
            for variant in calibration.variants:
                if unknown := set(variant["set"]) - names:
                    raise ValueError(f"variant {variant['name']!r} changes unknown {sorted(unknown)}")
        except (KeyError, TypeError, AttributeError) as exc:
            raise ValueError(f"investment decisions are not described correctly: {exc!r}") from exc
        return calibration

    def to_dict(self) -> dict[str, Any]:
        """Return the content of the file, for the manifest."""
        return {
            "base_year": self.base_year,
            "first_year": self.first_year,
            "parameters": [dict(entry) for entry in self.parameters],
            "variants": [dict(entry) for entry in self.variants],
            "assumptions": list(self.assumptions),
        }

    def with_variant(self, variant: Mapping[str, Any]) -> Calibration:
        """Return the same model with the values of one variant."""
        changed: Mapping[str, Any] = variant["set"]
        return replace(
            self,
            parameters=tuple(
                {**entry, "value": changed.get(entry["name"], entry["value"])} for entry in self.parameters
            ),
        )

    def tested_range(self, name: str) -> tuple[float, float] | None:
        """Return the lowest and the highest value a parameter takes, None if it never changes."""
        tested = [variant["set"][name] for variant in self.variants if name in variant["set"]]
        if not tested:
            return None
        central = next(entry["value"] for entry in self.parameters if entry["name"] == name)
        numbers: list[float] = []
        for value in (central, *tested):
            numbers += value.values() if isinstance(value, dict) else np.ravel(value).tolist()
        return min(numbers), max(numbers)

    def by_tenth(self, name: str) -> np.ndarray:
        """Return a value for each tenth."""
        value = next(entry["value"] for entry in self.parameters if entry["name"] == name)
        return np.broadcast_to(np.asarray(value, dtype=float), (TENTHS,))

    def number(self, name: str) -> float:
        """Return a value that is the same for all."""
        return float(self.by_tenth(name)[0])

    def by_year(self, name: str) -> dict[int, float]:
        """Return a yearly percentage as shares. Years are text in a JSON file."""
        value = next(entry["value"] for entry in self.parameters if entry["name"] == name)
        return {int(year): float(share) / 100 for year, share in value.items()}


def load_calibration(path: Path) -> Calibration:
    """Read an ``investment.json`` file.

    Raises:
        ValueError: If the file cannot be read or misses a source.
    """
    try:
        return Calibration.from_dict(json.loads(path.read_text(encoding="utf-8")))
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path.name} cannot be read: {exc}") from exc
