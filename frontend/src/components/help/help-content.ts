// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import type { StageKey, SubView } from "@/types/workspace";

export interface HelpEntry {
  title: string;
  summary: string;
  tips: string[];
  concepts?: Array<{ term: string; definition: string }>;
}

export const HELP_CONTENT: Record<string, HelpEntry> = {
  "portfolio": {
    title: "Portfolio Composition",
    summary: "Compose policy templates into a single reform package with inline parameter editing.",
    tips: [
      "A portfolio of one policy is valid — single-policy portfolios are fully supported",
      "The order of the policies changes nothing: their amounts add up",
      "Use year schedules to phase in rate changes over the simulation horizon",
      "Two carbon taxes on the same fuel in the same year add up, and the screen says so",
      "Saved portfolios are independent of scenarios — saving a portfolio does not save the scenario",
    ],
    concepts: [
      { term: "Policy Portfolio", definition: "A bundle of one or more policy templates combined into a coherent reform package." },
      { term: "Year Schedule", definition: "A per-year rate mapping that allows gradual phase-in of policy changes over time." },
    ],
  },
  "configuration:template": {
    title: "Choose Policy Template",
    summary: "Select a policy template that defines the reform to simulate.",
    tips: [
      "Each template maps to an OpenFisca policy type with predefined parameters",
      "Custom templates can be created with the 'Create Custom Template' button",
      "The template determines which parameters are available for configuration in the next step",
    ],
  },
  "configuration:parameters": {
    title: "Configure Parameters",
    summary: "Adjust policy parameters to define your specific reform scenario.",
    tips: [
      "Parameter values define the details of your reform — tax rates, thresholds, exemptions",
      "Changes from default values are tracked and shown in the assumptions review",
      "Use realistic values based on published policy proposals for meaningful analysis",
    ],
    concepts: [
      { term: "Parameter Overrides", definition: "Changes to default template values that define how your reform differs from the baseline." },
    ],
  },
  "configuration:assumptions": {
    title: "Review Assumptions",
    summary: "Verify all assumptions and data sources before running the simulation.",
    tips: [
      "The assumption review lists every parameter value and data source used in the simulation",
      "All assumptions are recorded in the run manifest for reproducibility",
      "Proceed to simulation when you are satisfied with the configuration",
    ],
  },
  "run": {
    title: "Run Simulation",
    summary: "Execute the configured simulation across the specified year range.",
    tips: [
      "Each year is computed with the policy, and with what you compare it with: today's law or no carbon tax",
      "Results include distributional impact, fiscal balance, and welfare indicators",
      "Each run gets a unique ID for tracking, export, and cross-run comparison",
    ],
  },
  "progress": {
    title: "Simulation in Progress",
    summary: "The simulation is computing results for each year in the range.",
    tips: [
      "Year-by-year computation ensures demographic transitions and behavioral responses are captured",
      "Results are typically ready within a few seconds for standard-sized populations",
    ],
  },
  "runner": {
    title: "Simulation Runner",
    summary: "Configure and execute a full multi-year simulation run with explicit controls.",
    tips: [
      "Set start and end years to define the simulation horizon",
      "An explicit seed ensures reproducible results — leave blank for random",
      "Past simulation results are listed below the configuration form",
    ],
  },
  "results": {
    title: "Results Overview",
    summary: "Explore the distributional impact of your reform across tenths of households.",
    tips: [
      "Bars above zero mean that households gain income, below zero that they lose some",
      "The starting point is written above the figures: the carbon tax in force today, unless you chose no carbon tax",
      "The range shows how far the result moves when one documented input changes",
      "Use 'Compare Runs' to see the effects of several runs side by side",
      "Export data as CSV (for spreadsheets) or Parquet (for programmatic analysis) from the Data & Export tab",
    ],
  },
  "comparison": {
    title: "Comparison Dashboard",
    summary: "Compare the revenue and the effect on household income of up to 5 runs.",
    tips: [
      "Select 2–5 completed runs from the list, then click Compare",
      "The other runs are compared with the first one you select",
      "The range of a difference changes the same input in both runs",
    ],
    concepts: [
      { term: "Tenth", definition: "Households are sorted by income, divided by their consumption units when the population gives them, and split into ten groups. The groups have the same size unless many households have the same income." },
    ],
  },

  // Stage-level keys
  "policies": {
    title: "Policy",
    summary: "Browse policy templates and compose a portfolio inline — no multi-step wizard. A single policy is a valid portfolio.",
    tips: [
      "The template browser (left) and composition panel (right) are visible simultaneously — no separate steps",
      "Add a single policy template to create a portfolio of one; the amounts of several policies add up",
      "A run simulates the policies shown here, saved or not",
      "Save, Load, Clone, and Clear operate on the portfolio only — scenario operations are separate",
      "The nav rail shows a completion checkmark once a policy is chosen",
    ],
    concepts: [
      { term: "Policy Portfolio", definition: "A bundle of one or more policy templates combined into a coherent reform package. Portfolios are saved independently of scenarios." },
      { term: "Year Schedule", definition: "A per-year rate mapping that allows gradual phase-in of policy changes over time." },
      { term: "Inline Composition", definition: "The template browser and composition panel are always visible side-by-side, eliminating the need for a step-by-step wizard flow." },
    ],
  },
  "population": {
    title: "Population Library",
    summary: "Choose the households that the policies apply to: a population built from public statistics, or your own table.",
    tips: [
      "Click Select to use a population in your scenario",
      "Click Sources and checks to see where the figures come from, what was assumed, and how the totals compare with published ones",
      "Click Preview for the first 100 rows, or Explore for the figures of each column",
      "Click Upload to send your own table, in CSV or Parquet. It is checked first, and refused with a reason if something is wrong",
      "You can delete the tables that were uploaded, not the built-in populations",
    ],
    concepts: [
      { term: "Row and household", definition: "One row can stand for many households that are alike. Its weight (household_weight) says how many." },
      { term: "Check", definition: "A total computed on the population, next to the figure that a public institution published. It fails when the gap is larger than the tolerance." },
    ],
  },
  "population/inspect": {
    title: "Population in detail",
    summary: "The rows, the figures of each column, a summary, and how the population was made.",
    tips: [
      "Table: click a column header to sort, type in a filter box to keep some rows",
      "Profile: choose a column on the left to see how its values are spread",
      "Profile: choose a second column under Cross-tabulate with to see both together",
      "Summary: columns with more than 10% of empty cells are in amber, more than 50% in red",
      "Sources and checks: the public sources with their links, the assumptions with their other plausible values, and the comparison with published figures",
    ],
    concepts: [
      { term: "Percentile", definition: "10% of the households are below the 10th percentile (p10), half are below the median." },
      { term: "Cross-tabulation", definition: "How the values of one column are spread among those of another." },
    ],
  },
  "engine": {
    title: "Scenario Configuration",
    summary: "Assemble your scenario: bind portfolio and population, configure time horizon and seed. Cross-stage validation must pass before running.",
    tips: [
      "Set the first and the last year simulated. Max 50 years.",
      "Turn on investment decisions to let households buy cars and heating systems over the years. The values used and their sources are listed below the box.",
      "Keep groups only to save space: the effects are the same, but you can no longer export the households.",
      "The right panel shows a live validation checklist — all red checks must be resolved before Run is enabled.",
      "Save Scenario persists the full configuration (portfolio + population + scenario settings) to your saved list.",
      "Clone Scenario creates a copy with '(copy)' appended — useful for sensitivity analysis variants.",
      "The memory preflight check runs when you click Run — it estimates if your population fits in RAM.",
    ],
    concepts: [
      { term: "Random Seed", definition: "A value that initialises the random number generator, ensuring reproducible stochastic results." },
      { term: "Cross-stage validation", definition: "A checklist that verifies portfolio, population, time horizon, and memory constraints are all satisfied before the simulation can run." },
    ],
  },

  // Stage 4 sub-view keys
  "results/runner": {
    title: "Simulation Runner",
    summary: "Configure and execute a full multi-year simulation run with explicit controls.",
    tips: [
      "First launch? Click Try the demo, then Run Simulation, to see your first distributional chart.",
      "Set start and end years to define the simulation horizon",
      "An explicit seed ensures reproducible results — leave blank for random",
      "Past simulation results are listed below the configuration form",
    ],
  },
  "onboarding": {
    title: "Getting Started",
    summary: "Welcome to ReformLab — your environmental policy analysis workspace.",
    tips: [
      "Click the scenario name in the top bar to switch scenarios, create new, or reset to the demo.",
      "The demo scenario is pre-configured with the Carbon Tax + Dividend template — just click Run.",
      "Use the nav rail on the left to move between Policies, Population, Scenario, and Results stages.",
    ],
  },
  "results/comparison": {
    title: "Comparison Dashboard",
    summary: "Compare the revenue and the effect on household income of up to 5 runs.",
    tips: [
      "Select 2–5 completed runs from the list, then click Compare",
      "The other runs are compared with the first one you select",
      "The range of a difference changes the same input in both runs",
    ],
    concepts: [
      { term: "Tenth", definition: "Households are sorted by income, divided by their consumption units when the population gives them, and split into ten groups. The groups have the same size unless many households have the same income." },
    ],
  },
};

export function getHelpEntry(activeStage: StageKey, activeSubView: SubView | null): HelpEntry {
  if (activeSubView) {
    const subKey = `${activeStage}/${activeSubView}`;
    if (HELP_CONTENT[subKey]) return HELP_CONTENT[subKey]!;
  }
  return HELP_CONTENT[activeStage] ?? HELP_CONTENT["policies"]!;
}
