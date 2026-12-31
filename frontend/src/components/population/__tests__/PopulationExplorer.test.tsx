// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The explorer shows what the server gave, and nothing else. */

import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/populations", () => ({
  getPopulation: vi.fn(),
  getPopulationPreview: vi.fn(),
  getPopulationProfile: vi.fn(),
  getPopulationCrosstab: vi.fn(),
}));

import { mockPopulationDetail, text } from "@/__tests__/mock-library";
import { ApiError } from "@/api/client";
import { getPopulation, getPopulationPreview, getPopulationProfile } from "@/api/populations";
import { OTHER, toBars } from "@/components/population/crosstab";
import { PopulationExplorer } from "@/components/population/PopulationExplorer";

const FUEL = { type: "categorical" as const, count: 10, nulls: 1, null_pct: 10, cardinality: 2, value_counts: [] };

beforeEach(() => {
  vi.mocked(getPopulation).mockResolvedValue(mockPopulationDetail({ name: "Ten rows", rows: 10, households: 26_800_000 }));
  vi.mocked(getPopulationPreview).mockResolvedValue({
    id: "ten-rows",
    name: "Ten rows",
    rows: [{ household_id: 1, income: 624.9998779296875 }],
    columns: [
      { name: "household_id", type: "integer", description: null },
      { name: "income", type: "float", description: text("Disposable income before the policy, EUR per year") },
    ],
    total_rows: 10,
  });
  vi.mocked(getPopulationProfile).mockResolvedValue({
    id: "ten-rows",
    columns: [{ name: "fuel", profile: FUEL, households: FUEL }, { name: "income", profile: FUEL, households: FUEL }],
  });
});

describe("PopulationExplorer", () => {
  it("shows the size of the population and the unit of its columns", async () => {
    render(<PopulationExplorer populationId="ten-rows" onBack={vi.fn()} />);
    expect(await screen.findByText("Ten rows")).toBeInTheDocument();
    expect(screen.getByText("10 rows for 26,800,000 households")).toBeInTheDocument();
    expect(screen.getByText("Disposable income before the policy, EUR per year")).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "625" })).toBeInTheDocument();

    await userEvent.setup().click(screen.getByRole("tab", { name: /summary/i }));
    expect(await screen.findByText("fuel")).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "income Disposable income before the policy, EUR per year" })).toBeInTheDocument();
    expect(screen.getAllByText("10.0%")).toHaveLength(2);
    expect(screen.getByText("26,800,000")).toBeInTheDocument();
  });

  it("never calls tax households households", async () => {
    vi.mocked(getPopulation).mockResolvedValue(mockPopulationDetail({ rows: 10, households: 39_000_000, unit: "tax_household" }));
    render(<PopulationExplorer populationId="ten-rows" firstTab="summary" onBack={vi.fn()} />);
    expect(await screen.findByText("10 rows for 39,000,000 tax households")).toBeInTheDocument();
    expect(await screen.findByText("tax households they stand for")).toBeInTheDocument();
  });

  it("gives the reason, and no figure, when the server cannot answer", async () => {
    const refusal = new ApiError({ what: "Not found", why: "No population file exists", fix: "" });
    vi.mocked(getPopulation).mockRejectedValue(refusal);
    vi.mocked(getPopulationPreview).mockRejectedValue(refusal);
    render(<PopulationExplorer populationId="lost" onBack={vi.fn()} />);

    expect(await screen.findByRole("alert")).toHaveTextContent("No population file exists");
    expect(screen.queryByText(/rows/)).not.toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });
});

describe("Sources and checks", () => {
  const openRecipe = async () => {
    render(<PopulationExplorer populationId="ten-rows" firstTab="recipe" onBack={vi.fn()} />);
    await screen.findByText("Checks against other figures");
  };

  it("shows every check next to the figure it is compared with, those that fail with their explanation", async () => {
    await openRecipe();
    expect(screen.getByText(/1 of 2 pass/)).toHaveTextContent("Do not rely on this population for the figures that fail.");
    const passes = screen.getByRole("row", { name: /tax on fuel/i });
    expect(passes).toHaveTextContent("2.90"); // with the decimals of the published figure
    expect(passes).toHaveTextContent("3.13");
    expect(passes).toHaveTextContent("-7.3%±10%");
    expect(within(passes).getByText("Passes")).toBeInTheDocument();
    const fails = screen.getByRole("row", { name: /tax at home/i });
    expect(fails).toHaveTextContent("-10.2%±10%");
    expect(within(fails).getByText("Fails")).toBeInTheDocument();
    // A figure that nobody published says so
    expect(passes).not.toHaveTextContent("our calculation");
    expect(fails).toHaveTextContent("2.1our calculation");
    expect(screen.getByRole("row", { name: "Not explained." })).toBeInTheDocument();
  });

  it("shows each assumption with its value, its range and its source, and says when one is missing", async () => {
    await openRecipe();
    const item = (label: string) => screen.getByText(label).closest("li")!;
    expect(item("Diesel cars drive more")).toHaveTextContent("1.58 (times)Other plausible values: 1 to 1.58The same in every tenth.Source: S1");
    expect(item("Fuel by car")).toHaveTextContent("petrol: 6.7 · diesel: 6.34 (litres)Other plausible values: 6 to 6.9No public source gives this value.");
    expect(item("Prices")).toHaveTextContent("the same Other plausible values: higher pricesSource: S1");
  });

  it("links to each source and to the exact file, and lists the steps and the warnings", async () => {
    await openRecipe();
    expect(screen.getByRole("link", { name: "Survey of the tests" })).toHaveAttribute("href", "https://example.org/survey");
    expect(screen.getByRole("link", { name: "Exact file used" })).toHaveAttribute("href", "https://example.org/survey.csv");
    expect(screen.getByText(/fingerprint \(SHA-256\) abc123/)).toBeInTheDocument();
    expect(screen.getByText(/licence: Open licence/)).toHaveTextContent("licence: Open licence (example.org)");
    expect(screen.getByRole("link", { name: "example.org" })).toHaveAttribute("href", "https://example.org/licence");
    expect(screen.getByText("rows: 1,680 · SHA-256: 9fb8")).toBeInTheDocument();
    expect(screen.getByText("The years are mixed.")).toBeInTheDocument();
  });

  it("says that nothing is known of the figures of an uploaded file", async () => {
    vi.mocked(getPopulation).mockResolvedValue(
      mockPopulationDetail({ origin: "uploaded", warnings: [text("There is no diesel.")], sources: [], steps: [], assumptions: [], checks: [] }),
    );
    render(<PopulationExplorer populationId="ten-rows" firstTab="recipe" onBack={vi.fn()} />);
    expect(await screen.findByText(/It does not know where its figures come from/)).toBeInTheDocument();
    expect(screen.getByText("There is no diesel.")).toBeInTheDocument();
    expect(screen.queryByText("Assumptions")).not.toBeInTheDocument();
  });
});

describe("toBars", () => {
  const pair = (region: string | null, fuel: string, region_count: number) => ({ region, fuel, region_count });
  const crossing = {
    col_a: "region",
    col_b: "fuel",
    data: [pair("North", "gas", 5), pair("North", "oil", 1), pair("South", "gas", 2), pair(null, "wood", 3)],
    truncated: false,
  };

  it("keeps every row, whatever the number of groups with a name", () => {
    for (const named of [1, 2, 5]) {
      const { bars, groups } = toBars(crossing, named);
      const total = bars.flatMap((bar) => groups.map((group) => Number(bar[`n:${group}`] ?? 0)));
      expect(total.reduce((sum, n) => sum + n, 0)).toBe(11);
    }
  });

  it("names the largest groups first and adds the others together", () => {
    const { bars, groups } = toBars(crossing, 1);
    expect(groups).toEqual(["gas", OTHER]);
    expect(bars).toEqual([
      { value: "North", "n:gas": 5, [`n:${OTHER}`]: 1 },
      { value: "South", "n:gas": 2 },
      { value: "(missing)", [`n:${OTHER}`]: 3 },
    ]);
  });
});
