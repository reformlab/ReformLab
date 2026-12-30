// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The explorer shows what the server gave, and nothing else. */

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/populations", () => ({
  getInvestmentDecisions: vi.fn().mockResolvedValue({ available: false, why: null, first_year: null, parameters: [], assumptions: [] }),
  getPopulationPreview: vi.fn(),
  getPopulationProfile: vi.fn(),
  getPopulationCrosstab: vi.fn(),
}));

import { setupResizeObserver } from "@/__tests__/workflows/helpers";
import { ApiError } from "@/api/client";
import { getPopulationPreview, getPopulationProfile } from "@/api/populations";
import { toBars } from "@/components/population/crosstab";
import { PopulationExplorer } from "@/components/population/PopulationExplorer";

const FUEL = { type: "categorical" as const, count: 10, nulls: 1, null_pct: 10, cardinality: 2, value_counts: [] };

beforeAll(() => { setupResizeObserver(); });

beforeEach(() => {
  vi.mocked(getPopulationPreview).mockResolvedValue({
    id: "ten-households",
    name: "Ten households",
    rows: [{ household_id: 1, fuel: "gas" }],
    columns: [
      { name: "household_id", type: "integer", description: "" },
      { name: "fuel", type: "string", description: "" },
    ],
    total_rows: 10,
  });
  vi.mocked(getPopulationProfile).mockResolvedValue({ id: "ten-households", columns: [{ name: "fuel", profile: FUEL }] });
});

describe("PopulationExplorer", () => {
  it("shows the size and the columns of the population", async () => {
    render(<PopulationExplorer populationId="ten-households" onBack={vi.fn()} />);
    expect(await screen.findByText("Ten households")).toBeInTheDocument();
    expect(screen.getByText("10 rows")).toBeInTheDocument();

    await userEvent.setup().click(screen.getByRole("tab", { name: /summary/i }));
    expect(await screen.findByText("fuel")).toBeInTheDocument();
    expect(screen.getByText("10.0%")).toBeInTheDocument();
  });

  it("shows how many households the rows stand for, when the file says it", async () => {
    const households = { ...FUEL, count: 26_800_000 };
    vi.mocked(getPopulationProfile).mockResolvedValue({
      id: "ten-households",
      columns: [{ name: "fuel", profile: FUEL, households }],
    });
    render(<PopulationExplorer populationId="ten-households" onBack={vi.fn()} />);
    expect(await screen.findByText("stand for 26,800,000 households")).toBeInTheDocument();
    expect(screen.getByText("10 rows")).toBeInTheDocument();
  });

  it("gives the reason, and no figure, when the server cannot answer", async () => {
    const refusal = new ApiError({ error: "x", what: "Not found", why: "No population file exists", fix: "", status_code: 404 });
    vi.mocked(getPopulationPreview).mockRejectedValue(refusal);
    render(<PopulationExplorer populationId="lost" onBack={vi.fn()} />);

    expect(await screen.findByRole("alert")).toHaveTextContent("No population file exists");
    expect(screen.queryByText(/rows/)).not.toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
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
    expect(groups).toEqual(["gas", "All other values"]);
    expect(bars).toEqual([
      { value: "North", "n:gas": 5, "n:All other values": 1 },
      { value: "South", "n:gas": 2 },
      { value: "(missing)", "n:All other values": 3 },
    ]);
  });
});
