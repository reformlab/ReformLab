// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The policies a scenario simulates: the ones step 1 shows, saved or not. */

import type { WorkspaceScenario } from "@/types/workspace";
import { loadCompositionDraft, type CompositionDraft } from "@/hooks/useCompositionDraft";

export interface ScenarioPolicy {
  /** What to call it on screen and in the results; null when there is nothing to simulate. */
  name: string | null;
  /** The policies as composed in step 1, when they differ from the saved set of the scenario. */
  unsaved: CompositionDraft | null;
}

export function scenarioPolicy(scenario: WorkspaceScenario | null): ScenarioPolicy {
  if (!scenario) return { name: null, unsaved: null };

  const draft = loadCompositionDraft();
  // Step 1 opens the saved set of the scenario instead of a draft of something else
  const isShown =
    draft !== null &&
    draft.scenarioId === scenario.id &&
    (!scenario.portfolioName || scenario.portfolioName === draft.savedPortfolioName) &&
    (draft.composition.length > 0 || draft.savedPortfolioName !== null);
  if (!isShown) return { name: scenario.portfolioName || scenario.policyType || null, unsaved: null };

  if (draft.composition.length === 0) return { name: null, unsaved: draft };
  const name = draft.savedPortfolioName ? `${draft.savedPortfolioName} (modified)` : "Unsaved policy set";
  return { name, unsaved: draft };
}
