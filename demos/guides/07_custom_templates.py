"""Describe a new type of policy, and put it in a policy set.

1. Write a frozen dataclass that extends PolicyParameters
2. Register it: register_policy_type() + register_custom_template()
3. Two types shipped this way — vehicle malus and energy poverty aid
4. Mix them with other policies in a PolicyPortfolio, save it and read it back

This describes a policy. Computing it is another matter: only the carbon tax is.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

# ---------------------------------------------------------------------------
# Setup: resolve paths and add src/ to sys.path
# ---------------------------------------------------------------------------
SCRIPT_DIR = Path(__file__).parent
REPO_ROOT = SCRIPT_DIR
while not (REPO_ROOT / "src").exists() and REPO_ROOT != REPO_ROOT.parent:
    REPO_ROOT = REPO_ROOT.parent

SRC_DIR = REPO_ROOT / "src"
if SRC_DIR.exists() and str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from reformlab.templates.schema import (
    BaselineScenario,
    PolicyParameters,
    YearSchedule,
    infer_policy_type,
    register_custom_template,
    register_policy_type,
)

OUTPUT_DIR = SCRIPT_DIR / "data" / "epic13_outputs"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

print(f"Repo root:  {REPO_ROOT}")
print(f"Output dir: {OUTPUT_DIR}")


# ---------------------------------------------------------------------------
# Section 2: The Custom Template Lifecycle
# ---------------------------------------------------------------------------
#
# The custom template API follows four steps:
#
#   1. Define a frozen dataclass   -> subclass PolicyParameters
#   2. Register policy type        -> register_policy_type("my_type")
#   3. Register template class     -> register_custom_template(type, MyParams)
#   4. Use in scenario/portfolio   -> infer_policy_type() resolves automatically
#
# Once registered, custom templates are indistinguishable from built-in
# types in scenarios, portfolios, and YAML serialization.


# ---------------------------------------------------------------------------
# Section 3: Define a Custom Template
# ---------------------------------------------------------------------------
#
# A simple custom template — a parking levy that charges a flat fee per
# vehicle based on urban zone.  Deliberately minimal to focus on the
# registration API, not computation logic.


@dataclass(frozen=True)
class ParkingLevyParameters(PolicyParameters):
    """Parking levy — flat charge per vehicle based on urban zone.

    Fields:
        levy_per_vehicle: EUR per vehicle per year.
    """

    levy_per_vehicle: float = 120.0

    def __post_init__(self) -> None:
        if self.levy_per_vehicle < 0:
            raise ValueError(
                f"levy_per_vehicle must be >= 0, got {self.levy_per_vehicle}"
            )


# Verify it's a proper PolicyParameters subclass
print(f"Is PolicyParameters subclass: {issubclass(ParkingLevyParameters, PolicyParameters)}")
print(f"Instance: {ParkingLevyParameters(rate_schedule={2026: 120.0})}")


# ---------------------------------------------------------------------------
# Section 4: Register and Use
# ---------------------------------------------------------------------------
#
# After registration:
# - infer_policy_type() resolves our class to the registered type
# - BaselineScenario accepts it as a valid policy
# - Portfolios can include it alongside built-in types

# Step 1: Register the policy type name
parking_type = register_policy_type("parking_levy")
print(f"Registered type: {parking_type}")

# Step 2: Link our class to the registered type
register_custom_template(parking_type, ParkingLevyParameters)
print("Template class registered: ParkingLevyParameters")

# Step 3: Verify inference works
policy = ParkingLevyParameters(
    rate_schedule={2026: 120.0, 2027: 130.0},
    levy_per_vehicle=150.0,
)
inferred = infer_policy_type(policy)
print(f"Inferred type: {inferred.value}")

# Step 4: Use in a BaselineScenario
scenario = BaselineScenario(
    name="Parking Levy 2026",
    year_schedule=YearSchedule(start_year=2026, end_year=2030),
    policy=policy,
)
print(f"Scenario: {scenario.name}, policy_type={scenario.policy_type.value}")


# ---------------------------------------------------------------------------
# Section 5: Built-in Custom Templates
# ---------------------------------------------------------------------------
#
# ReformLab ships two custom templates registered at import time:
#   - Vehicle malus (VehicleMalusParameters) — emission penalty
#   - Energy poverty aid (EnergyPovertyAidParameters) — income-conditioned aid
#
# They hold parameters only. No run applies them yet: the server refuses them,
# because their amounts have no source.

from reformlab.templates.energy_poverty_aid import EnergyPovertyAidParameters
from reformlab.templates.vehicle_malus import VehicleMalusParameters

print(f"Vehicle malus type: {infer_policy_type(VehicleMalusParameters(rate_schedule={2026: 50.0})).value}")
print(f"Energy poverty aid type: {infer_policy_type(EnergyPovertyAidParameters(rate_schedule={2026: 0.0})).value}")


# ---------------------------------------------------------------------------
# Section 6: Portfolios with Custom Templates
# ---------------------------------------------------------------------------
#
# Custom templates integrate seamlessly into portfolios alongside built-in
# types.  Here we compose a "Green Transition" portfolio:
#
#   Carbon tax     — Built-in — Revenue from carbon pricing
#   Vehicle malus  — Custom   — Penalize high-emission vehicles
#   Energy poverty — Custom   — Protect low-income households

from reformlab.templates.schema import CarbonTaxParameters
from reformlab.templates.portfolios.portfolio import PolicyConfig, PolicyPortfolio
from reformlab.templates.portfolios.composition import find_overlaps

carbon_params = CarbonTaxParameters(rate_schedule={2026: 44.6, 2027: 50.0})
malus_params = VehicleMalusParameters(rate_schedule={2026: 50.0, 2027: 55.0})
aid_params = EnergyPovertyAidParameters(
    rate_schedule={2026: 0.0, 2027: 0.0},
    income_ceiling=11000.0,
    energy_share_threshold=0.08,
    base_aid_amount=150.0,
)

green_portfolio = PolicyPortfolio(
    name="green-transition",
    policies=(
        PolicyConfig(
            policy_type=infer_policy_type(carbon_params),
            policy=carbon_params,
            name="carbon-tax",
        ),
        PolicyConfig(
            policy_type=infer_policy_type(malus_params),
            policy=malus_params,
            name="vehicle-malus",
        ),
        PolicyConfig(
            policy_type=infer_policy_type(aid_params),
            policy=aid_params,
            name="energy-aid",
        ),
    ),
)

print(f"Portfolio: {green_portfolio.name}")
print(f"Policies: {green_portfolio.policy_count}")
for p in green_portfolio.policies:
    print(f"  - {p.name} ({p.policy_type.value})")

overlaps = find_overlaps(green_portfolio)
print(f"\nPolicies that apply to the same thing: {len(overlaps)}")
for overlap in overlaps:
    print(f"  {overlap.description}")


# ---------------------------------------------------------------------------
# Section 7: YAML Round-Trip
# ---------------------------------------------------------------------------
#
# Portfolios with custom templates can be serialized to YAML and reloaded
# with all custom fields preserved.

from reformlab.templates.portfolios.composition import dump_portfolio, load_portfolio

yaml_path = OUTPUT_DIR / "green_transition_portfolio.yaml"
dump_portfolio(green_portfolio, yaml_path)
print(f"Portfolio saved to: {yaml_path.name}")

print("\nYAML content:")
print(yaml_path.read_text(encoding="utf-8"))

# Reload from YAML — custom template modules must be imported first
# so that registration side effects have run
import reformlab.templates.vehicle_malus  # noqa: F401
import reformlab.templates.energy_poverty_aid  # noqa: F401

reloaded = load_portfolio(yaml_path)
print(f"Reloaded portfolio: {reloaded.name}")
print(f"Policies: {reloaded.policy_count}")

for p in reloaded.policies:
    print(f"  - {p.name} ({p.policy_type.value}): {type(p.policy).__name__}")

reloaded_malus = reloaded.policies[1].policy
original_malus = green_portfolio.policies[1].policy
print(f"\nVehicle malus emission_threshold preserved: {reloaded_malus.emission_threshold == original_malus.emission_threshold}")

reloaded_aid = reloaded.policies[2].policy
original_aid = green_portfolio.policies[2].policy
print(f"Energy poverty aid income_ceiling preserved: {reloaded_aid.income_ceiling == original_aid.income_ceiling}")
