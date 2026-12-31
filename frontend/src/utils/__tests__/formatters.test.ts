// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { beforeEach, describe, expect, it, vi } from "vitest";

import { setLanguage } from "@/language";
import {
  formatCurrency, formatDate, formatExact, formatFileSize, formatMark, formatNumber, formatPercent, formatRate, formatTimestamp, formatTotal,
  formatTyped,
} from "@/utils/formatters";

describe("formatters", () => {
  beforeEach(() => { setLanguage("en"); });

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

  it("write the marks of an axis with their own decimals: -1.5 bn is not -2 bn", () => {
    expect([-1.5e9, -1e9, -5e8, 0, 2.5e6, 1.25e9, 1.1e9].map(formatMark))
      .toEqual(["-€1.5 bn", "-€1 bn", "-€500 M", "€0", "€2.5 M", "€1.25 bn", "€1.1 bn"]);
  });

  it("follow the language of the screen", () => {
    const written = () => [
      formatNumber(1234.56, { decimals: 1 }), formatRate(44.6), formatTyped(44.6), formatCurrency(-1234), formatTotal(5.2e9), formatTotal(-197e6), formatTotal(792_624),
      formatPercent(0.444, { decimals: 1 }), formatFileSize(1.2e9), formatDate("2026-05-01"), formatDate("2026-05"), formatDate("not given"),
    ].map((text) => text.replaceAll("\u202f", "'").replaceAll("\u00a0", "~"));
    expect(written()).toEqual([
      "1,234.6", "€44.6", "44.6", "-€1,234", "€5.2 bn", "-€197 M", "€790,000", "44.4%", "1.2 GB", "May 1, 2026", "May 2026", "not given",
    ]);
    setLanguage("fr");
    expect(written()).toEqual([
      "1'234,6", "44,6~€", "44,6", "-1'234~€", "5,2~Md€", "-197~M€", "790'000~€", "44,4~%", "1,2~Go", "1 mai 2026", "mai 2026", "not given",
    ]);
  });

  it("write what is unknown as a dash", () => {
    for (const format of [formatNumber, formatCurrency, formatPercent, formatTimestamp]) {
      expect([format(null), format(undefined)]).toEqual(["—", "—"]);
    }
    expect(formatNumber(NaN)).toBe("NaN");
  });
});
