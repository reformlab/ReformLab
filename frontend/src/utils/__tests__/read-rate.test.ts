// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { afterEach, expect, it } from "vitest";

import { setLanguage } from "@/language";
import { readRate } from "@/utils/read-rate";

afterEach(() => { setLanguage("en"); });

it.each([
  ["44,6", 44.6],
  ["44.6", 44.6],
  [" 1 000 ", 1000],
  ["1\u202f000,5", 1000.5],
  ["1000", 1000],
  ["0", 0],
  ["", "Value required"],
  ["1,000", "Unclear: write 1000 or 1"],
  ["1.208", "Unclear: write 1208 or 1.2080"],
  ["10.500", "Unclear: write 10500 or 10.5"],
  ["10,500 €", "Unclear: write 10500 or 10.5"],
  ["1.2080", 1.208],
  ["0.125", 0.125],
  ["0,125", 0.125],
  ["1044.125", 1044.125],
  ["-50", "Must be 0 or more"],
  ["10 €", 10],
  ["10\u202f500\u00a0€", 10_500],
  ["€50", 50],
  ["€", "Value required"],
  ["10 %", "Must be a number"],
  ["10 € €", "Must be a number"],
  ["1 00", "Must be a number"],
  ["1e3", "Must be a number"],
])("reads %j as %j", (typed, expected) => {
  expect(readRate(typed)).toBe(expected);
});

it.each([
  ["12 %", 12],
  ["12,5%", 12.5],
  ["12.500 %", "Unclear: write 12500 or 12.5"],
  ["12 €", "Must be a number"],
])("reads %j as %j where a percentage is expected", (typed, expected) => {
  expect(readRate(typed, "%")).toBe(expected);
});

it("gives two readings that can be typed as they are written, in French too", () => {
  setLanguage("fr");
  expect(readRate("1.208")).toBe("Ambigu\u00a0: écrivez 1208 ou 1,2080");
  expect([readRate("1208"), readRate("1,2080")]).toEqual([1208, 1.208]);
});
