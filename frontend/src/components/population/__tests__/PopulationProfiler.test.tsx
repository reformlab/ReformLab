// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * Unit tests for PopulationProfiler.
 *
 * Tests:
 * - Column list renders all columns from profile data
 * - Selecting a numeric column shows histogram container
 * - Selecting a categorical column shows value counts container
 * - Cross-tab selector triggers crosstab callback
 */

import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { PopulationProfiler } from "@/components/population/PopulationProfiler";
import { mockPopulationProfile } from "@/__tests__/mock-population-explorer";

// ============================================================================
// Setup
// ============================================================================

beforeEach(() => {
  vi.clearAllMocks();
});

// ============================================================================
// Tests
// ============================================================================

describe("PopulationProfiler", () => {
  const defaultProps = {
    profile: mockPopulationProfile,
    meanings: { region: "Region where they live" },
    crosstab: { data: null, loading: false, error: null },
    onCrosstabRequest: vi.fn(),
  };

  it("renders the column list with all profile column names", () => {
    render(<PopulationProfiler {...defaultProps} />);
    expect(screen.getByRole("button", { name: /region.*Region where they live/ })).toBeInTheDocument();
    // Column names appear in both sidebar and panel header — at least one match expected
    expect(screen.getAllByText("income").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("region").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("housing_type").length).toBeGreaterThanOrEqual(1);
  });

  it("first column (income) is selected by default and shows numeric profile", () => {
    render(<PopulationProfiler {...defaultProps} />);
    // The panel header should show the column name
    expect(screen.getByRole("heading", { name: "Distribution of income" })).toBeInTheDocument();
    expect(screen.getByText("Percentiles")).toBeInTheDocument();
  });

  it("draws a bar for each band of the column", () => {
    render(<PopulationProfiler {...defaultProps} />);
    const [income] = mockPopulationProfile.columns;
    const bands = income.profile.type === "numeric" ? income.profile.histogram_buckets : [];
    expect(bands.length).toBeGreaterThan(0);
    expect(screen.getByRole("group", { name: "Distribution of income" }).querySelectorAll(".recharts-bar-rectangle")).toHaveLength(bands.length);
  });

  it("shows stats labels for numeric profile (min, max, mean)", () => {
    render(<PopulationProfiler {...defaultProps} />);
    expect(screen.getByText("min")).toBeInTheDocument();
    expect(screen.getByText("max")).toBeInTheDocument();
    expect(screen.getByText("mean")).toBeInTheDocument();
  });

  it("clicking a categorical column shows value counts chart", async () => {
    const user = userEvent.setup();
    render(<PopulationProfiler {...defaultProps} />);
    // Click on the region column in the sidebar
    const regionBtn = screen.getByRole("button", { name: /region/i });
    await user.click(regionBtn);
    await waitFor(() => {
      expect(screen.getByRole("group", { name: "Value counts for region" })).toBeInTheDocument();
    });
  });

  it("cross-tab selector triggers onCrosstabRequest when a column is selected", async () => {
    const onCrosstabRequest = vi.fn();
    const user = userEvent.setup();
    render(
      <PopulationProfiler
        {...defaultProps}
        onCrosstabRequest={onCrosstabRequest}
      />,
    );

    // Income is selected first: one bar per amount could not be read, so it cannot be crossed
    expect(screen.queryByRole("combobox", { name: /cross-tab/i })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /region/i }));
    const selector = screen.getByRole("combobox", { name: /cross-tab column selector/i });
    expect(within(selector).queryByRole("option", { name: "income" })).not.toBeInTheDocument();
    await user.selectOptions(selector, "housing_type");
    expect(onCrosstabRequest).toHaveBeenCalledWith("region", "housing_type", "households");
  });

  it("counts the households, or the rows on request", async () => {
    const onCrosstabRequest = vi.fn();
    const user = userEvent.setup();
    const columns = defaultProps.profile.columns.map((column) =>
      column.name === "region" ? { ...column, households: { ...column.profile, count: 26_000_000 } } : column,
    );
    render(<PopulationProfiler {...defaultProps} profile={{ id: "weighted", columns }} onCrosstabRequest={onCrosstabRequest} />);
    await user.click(screen.getByRole("button", { name: /region/i }));
    expect(screen.getByText("26,000,000")).toBeInTheDocument();
    await user.selectOptions(screen.getByRole("combobox", { name: /cross-tab/i }), "housing_type");
    expect(onCrosstabRequest).toHaveBeenLastCalledWith("region", "housing_type", "households");

    await user.selectOptions(screen.getByRole("combobox", { name: "Count" }), "rows");
    expect(screen.queryByText("26,000,000")).not.toBeInTheDocument();
    expect(onCrosstabRequest).toHaveBeenLastCalledWith("region", "housing_type", "rows");
  });

  it("shows the crossing of two columns", async () => {
    const user = userEvent.setup();
    const data = {
      col_a: "region",
      col_b: "housing_type",
      data: [{ region: "IDF", housing_type: "house", region_count: 3 }],
      truncated: false,
    };
    render(
      <PopulationProfiler
        {...defaultProps}
        crosstab={{ data, loading: false, error: null }}
      />,
    );
    await user.click(screen.getByRole("button", { name: /region/i }));
    expect(screen.getByRole("group", { name: "Cross-tab: region × housing_type" })).toBeInTheDocument();
  });

  it("renders column type badges (num/cat) in sidebar", () => {
    render(<PopulationProfiler {...defaultProps} />);
    const numBadges = screen.getAllByText("num");
    const catBadges = screen.getAllByText("cat");
    expect(numBadges.length).toBeGreaterThan(0);
    expect(catBadges.length).toBeGreaterThan(0);
  });
});
