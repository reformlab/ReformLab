// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { describe, expect, it } from "vitest";

import { mockPopulation, mockTemplate, text } from "@/__tests__/mock-library";
import serverAnswers from "@/__tests__/fixtures/server-answers.json";
import type { Decision, Policy } from "@/api/types";
import type { Scenario } from "@/types/workspace";
import { policyFromTemplate } from "@/utils/policies";
import { changed, exampleScenario, newScenario, notSaved, runRequest, whereSaved, whyNoRun } from "@/utils/scenario";

const { decisions: DECISIONS } = serverAnswers["GET /api/decisions"] as unknown as { decisions: Decision[] };
const POLICY = policyFromTemplate(mockTemplate("Tax A"), []);
const READY: Scenario = { ...newScenario(), policies: [POLICY], populationId: "made-up-100" };
const NOTHING_KNOWN = { populations: [], decisions: [], groupColumns: null, templates: [] };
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
    const groupColumns = { available: true, why: null, columns: [], rows: 10 };
    expect(whyNoRun(settings({ keep: "groups", groupBy: ["zone"] }), { ...NOTHING_KNOWN, groupColumns }))
      .toEqual(["This population has no column zone to group the results by."]);
    expect(whyNoRun(READY, { ...NOTHING_KNOWN, populations: [mockPopulation({ id: "other" })] }))
      .toEqual(["The population of this scenario is no longer in the library: choose another one in step 2."]);
  });

  it("says which decision is not possible, or not yet, and with which population it is", () => {
    const [car] = DECISIONS;
    const populations = [mockPopulation(), mockPopulation({ id: "fr-deciles-2017", name: "Ten households" })];
    const known = { ...NOTHING_KNOWN, decisions: [{ ...car, problems: { "made-up-100": text("The population has no column cars") } }], populations };
    expect(whyNoRun(settings({ decisions: ["car"] }), known))
      .toEqual([expect.stringMatching(/“Car” is not possible with this population\. The population has no column cars\. Possible with: Ten households/)]);
    expect(whyNoRun({ ...settings({ decisions: ["car"], startYear: 2020, endYear: 2020 }), populationId: "fr-deciles-2017", policies: [] }, known))
      .toContain("“Car” is simulated from 2023 on: change the first year, or turn it off.");
  });

  it("says when the same households would choose the same purchase twice", () => {
    const solar = DECISIONS.find(({ id }) => id === "solar_panels")!;
    const copy = { ...solar, id: "copy", name: "Copy", written: { ...solar.written, id: "copy" } };
    const renters = { ...copy, id: "sold", name: "Sold", written: { ...copy.written, id: "sold", who: { panels: ["large"] } } };
    const decisions = [solar, copy, renters].map((one) => ({ ...one, populations: ["made-up-100"], problems: {} }));
    expect(whyNoRun(settings({ decisions: ["solar_panels", "copy"] }), { ...NOTHING_KNOWN, decisions }))
      .toEqual(["“Solar panels” and “Copy” are the same purchase: households would choose twice. Turn off one of them, or remove its aid."]);
    // Those who already have panels are others than those who have none
    expect(whyNoRun(settings({ decisions: ["solar_panels", "sold"] }), { ...NOTHING_KNOWN, decisions })).toEqual([]);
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

it("what is saved nowhere is known for the policies and for the decisions, which no set holds", () => {
  const own = (price: number) => [{ id: "mine", name: "Mine", values: [{ value: price }] }];
  const set = { name: "Set", description: "", policies: [POLICY] };
  const inSet: Scenario = { ...READY, savedSet: set, ownDecisions: own(15_000) };
  expect(notSaved(inSet, [])).toEqual(["decisions"]);
  expect(whereSaved(inSet, [])).toBe("Set · your decisions are not saved");
  const saved = [{ ...READY, name: "Kept", ownDecisions: own(15_000) }];
  expect(notSaved(inSet, saved)).toEqual([]);
  expect(whereSaved({ ...inSet, savedSet: null, policiesChanged: true }, saved)).toBe('Saved with the scenario "Kept"');
  const changedSince = { ...READY, policiesChanged: true, ownDecisions: own(12_345) };
  expect(notSaved(changedSince, saved)).toEqual(["decisions"]);
  expect(whereSaved(changedSince, saved)).toBe("Not saved");
  expect(notSaved({ ...changedSince, policies: [] }, [])).toEqual(["policies", "decisions"]);
  expect(notSaved(exampleScenario(), [])).toEqual([]);
});

it("a run has the decision of each aid, and what this decision follows, in the order in which households take them", () => {
  const solar = DECISIONS.find(({ id }) => id === "solar_panels")!;
  const battery = { id: "battery", name: "Battery", who: { panels: ["large"] }, start: { battery: "none" }, options: [] };
  const roof = { id: "roof", name: "Roof", who: { battery: ["yes"] }, options: [] };
  const own = [roof, battery];
  const decisions = [...own.map((written) => ({ ...solar, id: written.id, population: null, written })), solar];
  const aid: Policy = { name: "Aid", policy_type: "purchase_aid", rate_schedule: {}, parameters: { decision: "roof", changes: {} } };
  const asked = (scenario: Scenario) => runRequest(scenario, [], decisions).decisions.map((one) => (typeof one === "string" ? one : one.id));
  expect(asked({ ...READY, ownDecisions: own, policies: [aid] })).toEqual(["solar_panels", "battery", "roof"]);
  expect(asked({ ...settings({ decisions: ["solar_panels"] }), ownDecisions: own })).toEqual(["solar_panels"]);
  // A copy fills the same column as its original: it does not follow it, and the one turned on counts
  const copy = { ...solar.written, id: "copy" };
  const both = [{ ...solar, id: "copy", written: copy }, ...decisions];
  const askedOf = (turnedOn: string[]) => runRequest({ ...settings({ decisions: turnedOn }), ownDecisions: own }, [], both).decisions.map((one) => (typeof one === "string" ? one : one.id));
  expect(askedOf(["copy"])).toEqual(["copy"]);
  expect(askedOf(["battery", "copy"])).toEqual(["copy", "battery"]);
  expect(askedOf(["battery", "solar_panels"])).toEqual(["solar_panels", "battery"]);
  // The server only knows the user's own ones in full
  expect(runRequest({ ...READY, ownDecisions: own, policies: [aid] }, [], decisions).decisions).toEqual(["solar_panels", own[1], roof]);
});
