// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { beforeEach, describe, expect, it } from "vitest";

import { saveCompositionDraft, type CompositionDraft } from "@/hooks/useCompositionDraft";
import type { WorkspaceScenario } from "@/types/workspace";
import { scenarioPolicy } from "@/utils/scenarioPolicy";

const scenario = (overrides: Partial<WorkspaceScenario> = {}) =>
  ({ id: "one", portfolioName: "carbon-50", policyType: null, ...overrides }) as WorkspaceScenario;

const draft = (overrides: Partial<CompositionDraft> = {}): CompositionDraft => ({
  composition: [
    { instanceId: "1", templateId: "flat", name: "Flat tax", policy_type: "carbon_tax", parameters: {}, rateSchedule: {} },
  ],
  resolutionStrategy: "error",
  instanceCounter: 1,
  savedPortfolioName: "carbon-50",
  scenarioId: "one",
  ...overrides,
});

describe("scenarioPolicy", () => {
  beforeEach(() => { localStorage.clear(); });

  it("has nothing without a scenario or a policy", () => {
    expect(scenarioPolicy(null)).toEqual({ name: null, unsaved: null });
    expect(scenarioPolicy(scenario({ portfolioName: null }))).toEqual({ name: null, unsaved: null });
  });

  it("is the saved set, or the template of the demo, when nothing is being composed", () => {
    expect(scenarioPolicy(scenario())).toEqual({ name: "carbon-50", unsaved: null });
    expect(scenarioPolicy(scenario({ portfolioName: null, policyType: "carbon-tax" })).name).toBe("carbon-tax");
  });

  it.each([
    ["a saved set that was changed", scenario(), draft(), "carbon-50 (modified)"],
    ["a set never saved", scenario({ portfolioName: null }), draft({ savedPortfolioName: null }), "Unsaved policy set"],
  ])("is what step 1 shows: %s", (_what, shown, composed, name) => {
    saveCompositionDraft(composed);
    expect(scenarioPolicy(shown)).toMatchObject({ name, unsaved: composed });
  });

  it("is empty once every policy of the saved set was removed", () => {
    saveCompositionDraft(draft({ composition: [] }));
    expect(scenarioPolicy(scenario()).name).toBeNull();
  });

  it.each([
    ["another scenario", draft({ scenarioId: "two" })],
    ["no known scenario", draft({ scenarioId: undefined })],
    ["another saved set", draft({ savedPortfolioName: "carbon-100" })],
    ["a set never saved", draft({ savedPortfolioName: null })],
  ])("ignores a draft of %s", (_what, other) => {
    saveCompositionDraft(other);
    expect(scenarioPolicy(scenario())).toEqual({ name: "carbon-50", unsaved: null });
  });
});
