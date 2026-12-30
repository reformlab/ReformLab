// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { describe, expect, it } from "vitest";

import type { SensitivityResponse } from "@/api/types";
import { fromZero } from "@/components/simulation/chart-theme";
import { money, rangeOfDifference, signedMoney } from "@/components/simulation/effects";

const run = (revenue: Record<string, number>, population = "p"): SensitivityResponse => ({
  data: {
    year: Object.keys(revenue).map(() => 2030),
    variant: Object.keys(revenue),
    label: Object.keys(revenue),
    source: Object.keys(revenue),
    revenue: Object.values(revenue),
    budget: Object.values(revenue),
  } as SensitivityResponse["data"],
  metadata: { population_id: population },
});
const difference = (a: SensitivityResponse, b: SensitivityResponse) => rangeOfDifference(a, b, "revenue", 2030);

describe("rangeOfDifference", () => {
  it("changes the same input in both runs", () => {
    expect(difference(run({ central: 10, survey: 8 }), run({ central: 6, survey: 5 }))).toEqual([3, 4]);
  });

  it("compares an input that only one run uses with the other run as it is", () => {
    const purchases = run({ central: 10, survey: 8, cheaper_electric_cars: 7 });
    expect(difference(purchases, run({ central: 6, survey: 5 }))).toEqual([1, 4]);
    expect(difference(run({ central: 6, survey: 5 }), purchases)).toEqual([-4, -1]);
  });

  it("gives no range for two populations", () => {
    expect(difference(run({ central: 10 }), run({ central: 6 }, "other"))).toBeNull();
  });
});

describe("money", () => {
  it("writes no sign before an amount that rounds to zero", () => {
    expect([money(-1e-6), signedMoney(-1e-6), signedMoney(1e-6)]).toEqual(["€0", "€0", "€0"]);
    expect([money(-5.5e9), signedMoney(6.8e9)]).toEqual(["-€5.5 bn", "+€6.8 bn"]);
  });
});

describe("fromZero", () => {
  it("keeps zero on the axis, whatever the sign of the bars", () => {
    expect(fromZero([-110, -230])).toEqual(["auto", 0]);
    expect(fromZero([110, 230])).toEqual([0, "auto"]);
    expect(fromZero([-110, 230])).toEqual([0, "auto"]);
  });
});
