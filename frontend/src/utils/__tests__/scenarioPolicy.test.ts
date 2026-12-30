// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { describe, expect, it } from "vitest";

import type { CompositionEntry } from "@/api/types";
import type { WorkspaceScenario } from "@/types/workspace";
import { scenarioPolicy } from "@/utils/scenarioPolicy";

const scenario = (overrides: Partial<WorkspaceScenario> = {}) =>
  ({ id: "one", portfolioName: "carbon-50", policyType: null, ...overrides }) as WorkspaceScenario;

const composed: CompositionEntry[] = [
  { instanceId: "1", templateId: "flat", name: "Flat tax", policy_type: "carbon_tax", parameters: {}, rateSchedule: {} },
];

describe("scenarioPolicy", () => {
  it("has nothing without a scenario or a policy", () => {
    expect(scenarioPolicy(null)).toEqual({ name: null, unsaved: null });
    expect(scenarioPolicy(scenario({ portfolioName: null }))).toEqual({ name: null, unsaved: null });
  });

  it("is the saved set, or the template of the demo, when nothing was changed", () => {
    expect(scenarioPolicy(scenario())).toEqual({ name: "carbon-50", unsaved: null });
    expect(scenarioPolicy(scenario({ unsavedPolicies: null })).name).toBe("carbon-50");
    expect(scenarioPolicy(scenario({ portfolioName: null, policyType: "carbon-tax" })).name).toBe("carbon-tax");
  });

  it.each([
    ["a saved set that was changed", { portfolioName: "carbon-50" }, "carbon-50 (modified)"],
    ["a set never saved", { portfolioName: null }, "Unsaved policy set"],
    ["the policy of the demo, changed", { portfolioName: null, policyType: "carbon-tax" }, "Unsaved policy set"],
  ])("is what step 1 shows: %s", (_what, overrides, name) => {
    const shown = scenario({ ...overrides, unsavedPolicies: composed });
    expect(scenarioPolicy(shown)).toEqual({ name, unsaved: composed });
  });

  it("is empty once every policy was removed", () => {
    expect(scenarioPolicy(scenario({ unsavedPolicies: [] }))).toEqual({ name: null, unsaved: [] });
  });
});
