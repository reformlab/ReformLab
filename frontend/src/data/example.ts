// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * The example a newcomer can run at once: who wins and who loses when a tax rises and is paid back.
 *
 * It keeps today's tax as it is and adds a second one, so that only the extra revenue is paid back. A single
 * tax of €100 paid back would also give back what the State keeps today, and every tenth would gain.
 */

import type { Policy } from "@/api/types";

export const EXAMPLE_NAME = "Example: a higher carbon tax, paid back equally";

export const EXAMPLE_NOTE =
  "This is an example, not a proposal. It keeps today's carbon tax of €44.60 per tonne of CO2, adds €55.40 to reach " +
  "€100, and pays the extra back to every household in equal parts. A household that uses little fuel gets back more " +
  "than it pays; one that uses a lot pays more than it gets back.";

function carbonTax(name: string, rate: number, redistribution_type: string): Policy {
  return {
    name,
    policy_type: "carbon_tax",
    rate_schedule: Object.fromEntries([2026, 2027, 2028, 2029, 2030].map((year) => [year, rate])),
    parameters: { covered_categories: ["transport_fuel", "heating_fuel", "natural_gas"], redistribution_type },
  };
}

export const EXAMPLE = {
  name: EXAMPLE_NAME,
  policies: [
    carbonTax("Carbon tax in force today", 44.6, ""),
    carbonTax("Extra carbon tax, paid back equally", 55.4, "lump_sum"),
  ],
  populationId: "fr-types-2019",
};
