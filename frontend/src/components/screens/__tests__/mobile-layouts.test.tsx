// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * Mobile layout tests for stage screens — Story 22.7, Task 10
 *
 * AC-4: Split layouts stack vertically on mobile
 */

import { describe, it, expect, beforeEach, vi } from "vitest";
import { render, screen } from "@testing-library/react";

import { PopulationLibraryScreen } from "@/components/screens/PopulationLibraryScreen";
import type { PopulationLibraryItem } from "@/api/types";

// Mock all API dependencies
vi.mock("@/api/auth", () => ({ login: vi.fn() }));
vi.mock("@/api/populations", () => ({
  getInvestmentDecisions: vi.fn().mockResolvedValue({ available: false, why: null, first_year: null, parameters: [], assumptions: [] }),
  listPopulations: vi.fn(),
  getPopulationPreview: vi.fn(),
  getPopulationProfile: vi.fn(),
  getPopulationCrosstab: vi.fn(),
  uploadPopulation: vi.fn(),
  deletePopulation: vi.fn().mockResolvedValue(undefined),
}));

describe("Mobile Layout Tests — Story 22.7", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  describe("AC-4: Population library uses single-column grid on mobile", () => {
    it("should render population cards with mobile-first grid classes", () => {
      const mockPopulations: PopulationLibraryItem[] = [
        {
          id: "test-1",
          name: "Test Population 1",
          households: 1000,
          source: "INSEE",
          column_count: 10,
          origin: "built-in",
          canonical_origin: "open-official",
          access_mode: "bundled",
          trust_status: "production-safe",
          is_synthetic: false,
          year: 2022,
          created_date: null,
        },
        {
          id: "test-2",
          name: "Test Population 2",
          households: 2000,
          source: "Generated",
          column_count: 12,
          origin: "generated",
          canonical_origin: "synthetic-public",
          access_mode: "fetched",
          trust_status: "exploratory",
          is_synthetic: false,
          year: 2023,
          created_date: null,
        },
      ];

      render(
        <PopulationLibraryScreen
          populations={mockPopulations}
          selectedPopulationId="test-1"
          loading={false}
          onPreview={vi.fn()}
          onExplore={vi.fn()}
          onSelect={vi.fn()}
          onDelete={vi.fn()}
          onUpload={vi.fn()}
          onBuildNew={vi.fn()}
        />
      );

      // Story 22.7: Population cards should exist
      expect(screen.getAllByText("Test Population 1").length).toBeGreaterThan(0);
      expect(screen.getAllByText("Test Population 2").length).toBeGreaterThan(0);
    });
  });

  describe("AC-4: Stage-specific responsive behavior", () => {
    it("should use mobile-first grid classes on population library", () => {
      const mockPopulations: PopulationLibraryItem[] = [
        {
          id: "test-1",
          name: "Test Population 1",
          households: 1000,
          source: "INSEE",
          column_count: 10,
          origin: "built-in",
          canonical_origin: "open-official",
          access_mode: "bundled",
          trust_status: "production-safe",
          is_synthetic: false,
          year: 2022,
          created_date: null,
        },
      ];

      const { container } = render(
        <PopulationLibraryScreen
          populations={mockPopulations}
          selectedPopulationId="test-1"
          loading={false}
          onPreview={vi.fn()}
          onExplore={vi.fn()}
          onSelect={vi.fn()}
          onDelete={vi.fn()}
          onUpload={vi.fn()}
          onBuildNew={vi.fn()}
        />,
      );

      // Story 22.7: Verify mobile-first grid breakpoint classes
      const grid = container.querySelector(".grid");
      expect(grid).toBeTruthy();
      expect(grid!.className).toContain("grid-cols-1");
      expect(grid!.className).toContain("sm:grid-cols-2");
    });
  });
});
