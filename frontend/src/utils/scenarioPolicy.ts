// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The policies a scenario simulates: the ones step 1 shows, saved or not. */

import type { CompositionEntry } from "@/api/types";
import type { WorkspaceScenario } from "@/types/workspace";

export interface ScenarioPolicy {
  /** What to call it on screen and in the results; null when there is nothing to simulate. */
  name: string | null;
  /** The policies as composed in step 1, when they differ from the saved set of the scenario. */
  unsaved: CompositionEntry[] | null;
}

export function scenarioPolicy(scenario: WorkspaceScenario | null): ScenarioPolicy {
  if (!scenario) return { name: null, unsaved: null };

  const { portfolioName, policyType } = scenario;
  const unsaved = scenario.unsavedPolicies ?? null;
  if (!unsaved) return { name: portfolioName || policyType || null, unsaved };
  if (unsaved.length === 0) return { name: null, unsaved };
  return { name: portfolioName ? `${portfolioName} (modified)` : "Unsaved policy set", unsaved };
}
