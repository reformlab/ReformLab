// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { describe, expect, it, vi } from "vitest";

import { formatCurrency, formatExact, formatNumber, formatPercent, formatTimestamp } from "@/utils/formatters";

describe("formatters", () => {
  it("write the same in every browser, whatever its language", () => {
    const format = vi.spyOn(Intl, "NumberFormat");
    const date = vi.spyOn(Intl, "DateTimeFormat");
    formatNumber(44.6);
    formatTimestamp("2026-05-13T14:48:07Z");
    expect([format.mock.calls[0][0], date.mock.calls[0][0]]).toEqual(["en-US", "en-US"]);
  });

  it("write numbers with separators and the decimals asked for", () => {
    expect([formatNumber(1234.56), formatNumber(1234.56, { decimals: 1 }), formatNumber(-1500), formatNumber(0)])
      .toEqual(["1,235", "1,234.6", "-1,500", "0"]);
    expect([formatExact(44.6), formatExact(100)]).toEqual(["44.6", "100"]);
  });

  it("write the sign of an amount before the euro", () => {
    expect([formatCurrency(1234.56), formatCurrency(-1234.56)]).toEqual(["€1,235", "-€1,235"]);
  });

  it("write a share as a percentage", () => {
    expect([formatPercent(0.44), formatPercent(-0.444, { decimals: 1 })]).toEqual(["44%", "-44.4%"]);
  });

  it("write a time with its seconds only when asked", () => {
    expect(formatTimestamp("2026-05-13T14:48:07Z")).toMatch(/^May 13, 2026, \d\d:48 [AP]M$/);
    expect(formatTimestamp("2026-05-13T14:48:07Z", "full")).toMatch(/:48:07 [AP]M$/);
    expect(formatTimestamp("not a date")).toBe("not a date");
  });

  it("write what is unknown as a dash", () => {
    for (const format of [formatNumber, formatCurrency, formatPercent, formatTimestamp]) {
      expect([format(null), format(undefined)]).toEqual(["—", "—"]);
    }
    expect(formatNumber(NaN)).toBe("NaN");
  });
});
