// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The help beside each step. What the screen already says is not repeated here. */

import type { StageKey } from "@/types/workspace";

export interface HelpEntry {
  summary: string;
  tips: string[];
  words?: { word: string; meaning: string }[];
}

const WELCOME: HelpEntry = {
  summary: "A study takes four steps, in the panel on the left. You can go back to any of them.",
  tips: [
    "Policy: the carbon taxes to simulate, and their rates",
    "Population: the households they apply to",
    "Run: the years, and what the effects are compared with",
    "Results: who pays, who gains, and the range of the figures",
  ],
};

const HELP: Record<StageKey, HelpEntry> = {
  policies: {
    summary: "Choose what to simulate. Only carbon taxes are computed today.",
    tips: [
      "Several taxes add up: the screen says so when they apply to the same fuels",
      "The taxes you choose replace the one in force today. To raise it, choose a tax with the new total rate, or add a second tax to one of €44.6",
      "You do not need to save to run. Save to find the policies again, or to share them",
    ],
    words: [
      { word: "Rate", meaning: "What is paid for each tonne of CO2 that the fuels give off. In France it has been €44.6 since 2018." },
    ],
  },
  population: {
    summary: "Choose the households: a population built from public statistics, or your own table.",
    tips: [
      "Sources and checks shows where the figures come from, what was supposed, and how the totals compare with published ones",
      "A table that you upload is checked first, and refused with a reason if something is wrong",
      "You can delete the tables that were uploaded, not the built-in populations",
    ],
    words: [
      { word: "Row", meaning: "One row can stand for many households that are alike. Its weight (household_weight) says how many." },
      { word: "Check", meaning: "A total computed on the population, next to the figure that a public institution published. It fails when the gap is larger than the tolerance." },
    ],
  },
  run: {
    summary: "Each year is computed twice: with the policies, and with what you compare them with.",
    tips: [
      "Investment decisions let households buy cars and heating systems over the years. The values used and their sources are listed below the box",
      "Results kept on the server: keep only groups to save space. The effects are the same, but the households can no longer be downloaded",
    ],
  },
  results: {
    summary: "Above zero, households gain income. Below zero, they lose some.",
    tips: [
      "Change the year above the chart. If the population says more of its households, group them by housing or heating too",
      "Each run is kept: find it again in the list, and tick several to compare them",
    ],
    words: [
      { word: "Tenth", meaning: "Households are sorted by income, divided by their consumption units when the population gives them, and split into ten groups. The groups have the same size unless many households have the same income." },
      { word: "Range", meaning: "How far a figure moves when one documented input changes. It is not a confidence interval. Under the chart, a table names the input behind each end." },
    ],
  },
};

const POPULATION_DETAIL: HelpEntry = {
  summary: "The rows, the figures of each column, a summary, and how the population was made.",
  tips: [
    "Table: click a column header to sort, type in a filter box to keep some rows",
    "Profile: choose a column on the left to see how its values are spread, and a second one under Cross-tabulate with to see both together",
    "Summary: columns with more than 10% of empty cells are in amber, more than 50% in red",
  ],
  words: [
    { word: "Percentile", meaning: "10% of the households are below the 10th percentile (p10), half are below the median." },
  ],
};

export function helpFor(stage: StageKey | null, detail: string | null): HelpEntry {
  if (stage === null) return WELCOME;
  return stage === "population" && detail ? POPULATION_DETAIL : HELP[stage];
}
