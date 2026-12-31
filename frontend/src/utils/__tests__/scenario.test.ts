// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { describe, expect, it } from "vitest";

import { mockPopulation, mockTemplate, text } from "@/__tests__/mock-library";
import type { Scenario } from "@/types/workspace";
import { policyFromTemplate } from "@/utils/policies";
import { changed, exampleScenario, newScenario, whyNoRun } from "@/utils/scenario";

const POLICY = policyFromTemplate(mockTemplate("Tax A"), []);
const READY: Scenario = { ...newScenario(), policies: [POLICY], populationId: "made-up-100" };
const NOTHING_KNOWN = { populations: [], investment: null, groupColumns: null, templates: [] };
const settings = (some: Partial<Scenario["settings"]>): Scenario => ({ ...READY, settings: { ...READY.settings, ...some } });

describe("whyNoRun", () => {
  it.each<[string, Scenario, string[]]>([
    ["nothing", READY, []],
    ["nothing for a single year", settings({ startYear: 2026, endYear: 2026 }), []],
    ["the steps to do", newScenario(), ["Choose a policy in step 1.", "Choose a population in step 2."]],
    ["the tax and its years", settings({ endYear: 2033 }), ['"Tax A" has no value for 2032 and 2033: give one in step 1.']],
    ["years in the wrong order", settings({ startYear: 2030, endYear: 2026 }), ["The last year comes before the first one."]],
  ])("gives %s", (_what, scenario, problems) => {
    expect(whyNoRun(scenario, NOTHING_KNOWN)).toEqual(problems);
  });

  it("gives what the server says of the population", () => {
    const investment = { available: false, why: text("This population does not describe cars."), first_year: null, parameters: [], words: {}, assumptions: [] };
    expect(whyNoRun(settings({ investmentDecisions: true }), { ...NOTHING_KNOWN, investment })).toEqual([investment.why.en]);
    const groupColumns = { available: true, why: null, columns: [], rows: 10 };
    expect(whyNoRun(settings({ keep: "groups", groupBy: ["zone"] }), { ...NOTHING_KNOWN, groupColumns }))
      .toEqual(["This population has no column zone to group the results by."]);
    expect(whyNoRun(READY, { ...NOTHING_KNOWN, populations: [mockPopulation({ id: "other" })] }))
      .toEqual(["The population of this scenario is no longer in the library: choose another one in step 2."]);
  });

  it("limits the number of years", () => {
    const century = { ...POLICY, rate_schedule: Object.fromEntries(Array.from({ length: 100 }, (_, i) => [2026 + i, 50])) };
    expect(whyNoRun({ ...settings({ endYear: 2076 }), policies: [century] }, NOTHING_KNOWN)).toEqual(["A run covers 50 years at most."]);
    expect(whyNoRun({ ...settings({ endYear: 2075 }), policies: [century] }, NOTHING_KNOWN)).toEqual([]);
  });
});

it("a scenario that changes forgets its last run, and its name unless the user wrote it", () => {
  const run = { ...exampleScenario(), lastRunId: "run-1" };
  expect(changed(run, { populationId: "other" }, [])).toMatchObject({ name: "", lastRunId: null, policiesChanged: false });
  expect(changed({ ...run, name: "Mine" }, { populationId: "other" }, []).name).toBe("Mine");
});
