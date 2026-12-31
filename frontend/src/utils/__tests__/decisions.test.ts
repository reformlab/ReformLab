// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { expect, it } from "vitest";

import type { Decision } from "@/api/types";
import { wordOf, wordsBy } from "@/utils/decisions";

const text = (en: string) => ({ en, fr: en });

it("says the groups of a column in the words of the population, then in those of the decision that fills it", () => {
  const decision = {
    words: { gas: text("old boiler"), "new gas": text("new gas boiler") },
    columns: { heating: { heating: text("Heating"), gas: text("gas") } },
  } as unknown as Decision;

  const words = wordsBy("heating", decision);
  expect(wordOf("gas", words)).toBe("gas");
  expect(wordOf("new gas", words)).toBe("new gas boiler"); // the decision puts it in the column: no population knows it
  expect(wordOf("new gas", wordsBy("another column", decision))).toBe("new gas boiler");
});
