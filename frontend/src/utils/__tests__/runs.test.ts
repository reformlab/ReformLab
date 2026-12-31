// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { expect, it } from "vitest";

import serverAnswers from "@/__tests__/fixtures/server-answers.json";
import { mockPolicy, mockRun, mockTemplate, text } from "@/__tests__/mock-library";
import type { Decision, ResultListItem, Template } from "@/api/types";
import { say } from "@/language";
import { withAids } from "@/utils/decisions";
import { policyFromTemplate } from "@/utils/policies";
import { aboutRun, distinctTitles, underTitle } from "@/utils/runs";

const AT = "2026-03-08T08:25:10";

it.each<[string, Partial<ResultListItem>, string[]]>([
  ["the policies", { policies: [mockPolicy("Carbon tax", 150)] }, ["My tax: Carbon tax, €80 per tonne", "My tax: Carbon tax, €150 per tonne"]],
  ["the population", { population_name: "mine.csv" }, ["My tax (A hundred made-up households)", "My tax (mine.csv)"]],
  ["the years", { end_year: 2026 }, ["My tax (2026–2030)", "My tax (2026)"]],
  ["the purchases", { investment_decisions: true }, ["My tax", "My tax (with decisions of households)"]],
  ["the starting point", { compare_with: "none" }, ["My tax", "My tax (compared with no carbon tax)"]],
  ["the minute", { timestamp: "2026-03-08T08:26:10" }, ["My tax (Mar 08, 2026, 08:25 AM)", "My tax (Mar 08, 2026, 08:26 AM)"]],
  ["the second", { timestamp: "2026-03-08T08:25:11" }, ["My tax (Mar 08, 2026, 08:25:10 AM)", "My tax (Mar 08, 2026, 08:25:11 AM)"]],
])("two runs of the same name are told apart by %s when it is what differs", (_what, other, titles) => {
  expect(distinctTitles([mockRun({ timestamp: AT }), mockRun({ timestamp: AT, ...other })], [])).toEqual(titles);
});

it("two reforms of the same name are told apart by the values that differ only", () => {
  const cut = (changes: Record<string, number>) => mockRun({
    timestamp: AT, portfolio_name: "My cut", policies: [{ name: "Cut", policy_type: "tax_benefit", rate_schedule: {}, parameters: { changes } }],
  });
  const rate = (name: string, label: string, in_force: number) =>
    ({ name, group: text("Rates"), label: text(label), unit: text(""), percent: true, in_force, lowest: 0, highest: 1, source: "the law" });
  const default_policy = { rate_schedule: {}, changes: {} };
  const templates = [mockTemplate("Cut", { type: "tax_benefit", default_policy, parameters: [rate("first_rate", "First rate", 0.14), rate("second_rate", "Second rate", 0.31)] })];
  expect(distinctTitles([cut({ first_rate: 0.11, second_rate: 0.3 }), cut({ first_rate: 0.12, second_rate: 0.3 })], templates))
    .toEqual(["My cut: First rate: 11% instead of 14%", "My cut: First rate: 12% instead of 14%"]);
});

it("the values of an aid are under its title, which they do not say again", () => {
  const { templates } = serverAnswers["GET /api/templates"] as unknown as { templates: Template[] };
  const { decisions } = serverAnswers["GET /api/decisions"] as unknown as { decisions: Decision[] };
  const listed = withAids(templates, decisions, "fr-types-2019");
  const example = policyFromTemplate(listed.find(({ name }) => say(name).startsWith("Heat pumps: back to"))!, []);
  const run = mockRun({ policies: [example], portfolio_name: example.name });
  expect(underTitle(run, listed)).toMatch(/^Bonus: certificates added .*: very modest incomes: 0\sMWh cumac instead of 358\sMWh cumac · /);
  expect(underTitle({ ...run, portfolio_name: "My aid" }, listed)).toMatch(/^Heat pumps: back to the aid before 11 December 2026 · Bonus: /);
});

it("the line of a run says the choices of step 3 that are not the usual ones", () => {
  expect(aboutRun(mockRun({ timestamp: AT, keep: "groups", investment_decisions: true, compare_with: "none" }))).toBe(
    "A hundred made-up households · 2026–2030 · with decisions of households · compared with no carbon tax · " +
      "Mar 08, 2026, 08:25 AM · only groups kept",
  );
});
