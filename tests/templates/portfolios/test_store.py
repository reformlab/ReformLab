# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Policy sets saved as files."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from reformlab.templates import (
    CarbonTaxParameters,
    PolicyConfig,
    PolicyError,
    PolicyPortfolio,
    PolicySetNotFoundError,
    PolicySetStore,
)
from reformlab.templates.packs import list_templates, load_template


def _tax(rate: float, name: str = "tax") -> PolicyPortfolio:
    policy = CarbonTaxParameters(rate_schedule={2026: rate}, redistribution_type="lump_sum")
    return PolicyPortfolio(name=name, policies=(PolicyConfig(policy=policy, name="Carbon tax"),))


@pytest.fixture()
def store(tmp_path: Path) -> PolicySetStore:
    return PolicySetStore(tmp_path / "saved")


@pytest.mark.parametrize("template", list_templates())
def test_a_saved_set_is_read_back(store: PolicySetStore, template: str) -> None:
    policy_set = PolicyPortfolio(name="mine", policies=(PolicyConfig(policy=load_template(template).policy),))
    version_id = store.save(policy_set, "mine")

    assert PolicySetStore(store.path).get("mine") == policy_set
    assert store.latest_version("mine") == version_id
    assert store.names() == ["mine"]


def test_the_folder_can_come_from_the_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REFORMLAB_REGISTRY_PATH", str(tmp_path))

    assert PolicySetStore().path == tmp_path


def test_the_version_depends_only_on_the_content(store: PolicySetStore) -> None:
    whole = store.save(_tax(50), "tax")  # a browser sends 50, a file gives back 50.0

    assert store.save(_tax(50.0), "tax") == whole
    assert store.save(_tax(60.0), "tax") != whole


def test_saving_again_keeps_the_previous_versions(store: PolicySetStore) -> None:
    first, second = store.save(_tax(50.0), "tax"), store.save(_tax(60.0), "tax")

    assert store.get("tax") == _tax(60.0)
    versions = yaml.safe_load((store.path / "tax" / "metadata.yaml").read_text())["versions"]
    assert [(version["version_id"], version["parent_version"]) for version in versions] == [
        (first, None),
        (second, first),
    ]
    assert (store.path / "tax" / "versions" / f"{first}.yaml").exists()


def test_going_back_to_an_earlier_content_makes_it_the_latest(store: PolicySetStore) -> None:
    for rate in (50.0, 60.0, 50.0):
        store.save(_tax(rate), "tax")

    assert store.get("tax") == _tax(50.0)


def test_what_only_the_screen_uses(store: PolicySetStore) -> None:
    store.save(_tax(50.0), "tax", {"policies": [{"name": "Carbon tax"}]})
    assert store.screen("tax") == {"policies": [{"name": "Carbon tax"}]}

    (store.path / "tax" / "metadata.json").write_text("not json")
    assert store.screen("tax") == {}

    store.save(_tax(60.0), "tax")
    assert not (store.path / "tax" / "metadata.json").exists()


def test_a_deleted_set_is_gone(store: PolicySetStore) -> None:
    store.save(_tax(50.0), "tax")
    assert not store.is_free("tax")
    store.delete("tax")

    assert store.is_free("tax")
    assert store.names() == []
    for read in (store.get, store.latest_version, store.delete):
        with pytest.raises(PolicySetNotFoundError, match="'tax' not found"):
            read("tax")


@pytest.mark.parametrize("name", ["", " ", ".", "..", "../tax", "a/b", "a\\b", " tax", "/etc"])
def test_a_name_cannot_lead_out_of_the_store(store: PolicySetStore, name: str) -> None:
    for use in (store.get, store.is_free, store.delete, lambda name: store.save(_tax(1.0), name)):
        with pytest.raises(PolicyError, match="cannot be the name"):
            use(name)


def test_a_file_modified_by_hand_is_refused(store: PolicySetStore) -> None:
    path = store.path / "tax" / "versions" / f"{store.save(_tax(50.0), 'tax')}.yaml"
    path.write_text(path.read_text().replace("50.0", "51.0"))

    with pytest.raises(PolicyError, match="modified outside ReformLab"):
        store.get("tax")


_BEFORE = {
    "metadata.yaml": """\
name: taxes
created: '2026-12-30T15:27:32.530907+00:00'
latest_version: 11b6942ab4ea
_registry_type: portfolio
versions:
- version_id: 11b6942ab4ea
  timestamp: '2026-12-30T15:27:32.530907+00:00'
  parent_version: null
  change_description: ''
""",
    "versions/11b6942ab4ea.yaml": """\
$schema: portfolio.schema.json
name: taxes
version: '1.0'
description: "Deux taxes \\xE0 \\xE9"
policies:
- name: p0
  policy_type: carbon_tax
  policy:
    rate_schedule:
      2025: 50.0
      2026: 60.5
    covered_categories:
    - motor_fuel
    redistribution:
      type: progressive_dividend
      income_weights:
        decile_1: 1.5
- name: p1
  policy_type: carbon_tax
  policy:
    rate_schedule:
      2025: 10.0
_registry_type: portfolio
""",
}


def test_a_set_saved_before_the_format_changed_is_still_read(store: PolicySetStore) -> None:
    (store.path / "taxes" / "versions").mkdir(parents=True)
    for file, text in _BEFORE.items():
        (store.path / "taxes" / file).write_text(text)

    first = CarbonTaxParameters(
        rate_schedule={2025: 50.0, 2026: 60.5},
        covered_categories=("motor_fuel",),
        redistribution_type="progressive_dividend",
        income_weights={"decile_1": 1.5},
    )
    assert store.get("taxes") == PolicyPortfolio(
        name="taxes",
        description="Deux taxes à é",
        policies=(
            PolicyConfig(policy=first, name="p0"),
            PolicyConfig(policy=CarbonTaxParameters(rate_schedule={2025: 10.0}), name="p1"),
        ),
    )


def test_a_scenario_saved_by_an_older_version_is_left_alone(store: PolicySetStore) -> None:
    (store.path / "old").mkdir(parents=True)
    (store.path / "old" / "metadata.yaml").write_text(
        "name: old\nlatest_version: abc\n_registry_type: baseline\n"
    )

    assert store.names() == []
    assert not store.is_free("old")
    with pytest.raises(PolicySetNotFoundError):
        store.get("old")
    with pytest.raises(PolicyError, match="used by something else"):
        store.save(_tax(1.0), "old")
