// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { describe, expect, it } from "vitest";

import { text } from "@/__tests__/mock-library";
import type { SensitivityResponse } from "@/api/types";
import { rangeOf, rangeOfDifference, signedTotal, whoPays } from "@/components/simulation/effects";
import { setLanguage } from "@/language";
import { formatTotal } from "@/utils/formatters";

const run = (revenue: Record<string, number | null>, population = "p"): SensitivityResponse => ({
  data: {
    year: Object.keys(revenue).map(() => 2030),
    variant: Object.keys(revenue),
    label: Object.keys(revenue).map((name) => text(name)),
    source: Object.keys(revenue).map((name) => text(name)),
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

it("an amount that a run does not have has no range, rather than one of zero", () => {
  expect(rangeOf(run({ central: 10, survey: 8 }), "revenue", 2030)).toEqual([8, 10]);
  expect(rangeOf(run({ central: null, survey: null }), "revenue", 2030)).toBeNull();
  expect(rangeOf(run({ central: 10, survey: 8 }), "paid_purchase_aid", 2030)).toBeNull(); // nor of an aid that it does not have
  expect(rangeOf(run({ central: 10, survey: 8 }), "cost", 2030)).toEqual([-10, -8]);
});

describe("amounts", () => {
  it("writes no sign before an amount that rounds to zero", () => {
    expect([formatTotal(-1e-6), signedTotal(-1e-6), signedTotal(1e-6)]).toEqual(["€0", "€0", "€0"]);
  });

  it("writes billions and millions with their sign", () => {
    expect([formatTotal(-5.5e9), signedTotal(6.8e9)]).toEqual(["-€5.5 bn", "+€6.8 bn"]);
    expect([formatTotal(-197e6), formatTotal(197e6), signedTotal(197e6)]).toEqual(["-€197 M", "€197 M", "+€197 M"]);
  });
});

describe("whoPays", () => {
  const tenths = (effects: number[], ranges: Record<number, [number, number]> = {}) =>
    effects.map((effect, i) => ({ group: i + 1, effect, range: ranges[i + 1] ?? null }));

  it.each<[string, number[], number | null, string]>([
    ["some gain and some lose", [73, 49, 25, 7, -6, -12, -33, -33, -39, -30], 0, "tenths 5 to 10 lose income and tenths 1 to 4 gain some"],
    ["one tenth is apart", [-5, 9, -5, 0, 0, 0, 0, 0, 0, -1], 0, "tenths 1, 3 and 10 lose income and tenth 2 gains some"],
    ["everyone gains at the expense of the State", [80, 70], -5e9, "every tenth of households gains income: the State pays, as it gives up or pays back what today's tax brings in"],
    ["everyone gains and the budget is not known", [80, 70], null, "every tenth of households gains income"],
    ["everyone loses to the State", [-80, -70], 5e9, "every tenth of households loses income: the State receives it"],
    ["nothing changes", [0.2, -0.4], 0, "no tenth of households gains or loses income"],
  ])("says who when %s", (_what, effects, budget, answer) => {
    expect(whoPays(2026, tenths(effects), budget)).toBe(`On average in 2026, ${answer}.`);
  });

  it("says it in French as one would, without calling a change of each tenth a fall from one to the other", () => {
    setLanguage("fr");
    expect(whoPays(2026, tenths([5, 9, 5, 0, 0, -1], { 1: [-1, 9] }), 0)).toBe(
      "En moyenne en 2026, le revenu baisse dans le 6e dixième et augmente dans les dixièmes 1 à 3. " +
        "Mais il peut baisser ou augmenter dans le 1er dixième, selon les hypothèses testées.",
    );
    setLanguage("en");
  });

  it("says which tenths can change side", () => {
    expect(whoPays(2026, tenths([50, -6], { 1: [40, 60], 2: [-7, 9] }), 0))
      .toBe("On average in 2026, tenth 2 loses income and tenth 1 gains some. But tenth 2 can gain or lose, depending on the inputs tested.");
  });
});
