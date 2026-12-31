// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { expect, it } from "vitest";

import { policyText, whyNotOn } from "@/utils/policies";

const tax = (parameters: Record<string, unknown>) => ({ name: "Tax", policy_type: "carbon_tax", rate_schedule: {}, parameters });
const TENTHS = Object.fromEntries(Array.from({ length: 10 }, (_, i) => [`decile_${i + 1}`, 2 - i / 10]));

it.each<[Record<string, unknown>, string[]]>([
  [
    { covered_categories: ["transport_fuel", "natural_gas"], redistribution_type: "" },
    ["The State keeps what the tax brings in."],
  ],
  [
    {
      covered_categories: ["heating_fuel"],
      redistribution_type: "progressive_dividend",
      income_weights: TENTHS,
      thresholds: [{ name: "progressive_rate_multipliers", decile_1: 0.5 }],
      exemptions: [{ category: "heating_fuel", rate_reduction: 0.2 }],
    },
    [
      "The rate is 20% lower on heating oil.",
      "The rate is multiplied, from the lowest tenth to the highest: 0.5 · 1 · 1 · 1 · 1 · 1 · 1 · 1 · 1 · 1.",
      "All that the tax brings in is paid back, more to some tenths of households than to others. " +
        "Shares, from the lowest tenth to the highest: 2 · 1.9 · 1.8 · 1.7 · 1.6 · 1.5 · 1.4 · 1.3 · 1.2 · 1.1.",
    ],
  ],
])("tells what a tax does: %j", (parameters, lines) => {
  expect(policyText(tax(parameters))).toEqual(lines);
});

it("offers no policy on a population that only holds families with children, and says why", () => {
  const reform = { name: "Reform", policy_type: "tax_benefit", rate_schedule: {}, parameters: { changes: {} } };

  for (const policy of [tax({}), reform]) {
    expect(whyNotOn({ unit: "family" }, [policy])).toMatch(/only holds families with children, not all households/);
  }
  expect(whyNotOn({ unit: "household" }, [tax({})])).toBeNull();
});
