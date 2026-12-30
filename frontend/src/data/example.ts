// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * The example a newcomer can run at once: who wins and who loses when a tax rises and is paid back.
 *
 * It keeps today's tax as it is and adds a second one, so that only the extra revenue is paid back. A single
 * tax of €100 paid back would also give back what the State keeps today, and every tenth would gain.
 */

import type { Policy } from "@/api/types";
import { both, t, type Written } from "@/language";

function carbonTax(name: Written, rate: number, redistribution_type: string): Policy {
  return {
    name,
    policy_type: "carbon_tax",
    rate_schedule: Object.fromEntries([2026, 2027, 2028, 2029, 2030].map((year) => [year, rate])),
    parameters: { covered_categories: ["transport_fuel", "heating_fuel", "natural_gas"], redistribution_type },
  };
}

export const example = () => ({
  name: both(() => t.example.name),
  policies: [
    carbonTax(both(() => t.example.today), 44.6, ""),
    carbonTax(both(() => t.example.extra), 55.4, "lump_sum"),
  ],
  populationId: "fr-types-2019",
});
