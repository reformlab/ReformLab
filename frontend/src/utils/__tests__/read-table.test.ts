// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { expect, it } from "vitest";

import { setLanguage } from "@/language";
import { columnLimits, inLines, isCrossed, limitsOf, numberOf, readCells, wholeNumbers, writeCsv } from "../read-table";

it.each<[string, "en" | "fr", number | null]>([
  ["1 234,5", "fr", 1234.5], ["1\u202f234,5", "en", 1234.5], ["1,234.5", "fr", 1234.5], ["12,5 %", "en", 12.5], ["€40,000", "en", 40_000], ["−3", "en", -3],
  // The same cell is above a thousand in English, and near one in French
  ["1,234", "en", 1234], ["1,234", "fr", 1.234], ["0,125", "en", 0.125],
  ["n.d.", "fr", null], ["10 à 20", "fr", null], ["", "en", null],
])("reads %s in %s as a number", (cell, language, number) => {
  setLanguage(language);
  expect(numberOf(cell)).toBe(number);
});

it.each<[string, [number | null, number | null] | null]>([
  ["moins de 15 000 €", [null, 15_000]], ["15 000 à 24 999 €", [15_000, 24_999]], ["40 000 € et plus", [40_000, null]], ["10 à 20 k€", [10_000, 20_000]],
  ["under €15,000", [null, 15_000]], ["€15,000 to €24,999", [15_000, 24_999]], ["80 m² or more", [80, null]], ["40 à 79 m2", [40, 79]], ["2,5 – 3,5", [2.5, 3.5]],
  ["maison", null], ["2", null], ["20 à 10", null],
])("reads %s as limits", (cell, limits) => { expect(limitsOf(cell)).toEqual(limits); });

it("ends a range where the next one begins, so that no household falls between", () => {
  expect([...columnLimits(["moins de 10 000", "10 000 à 19 999", "20 000 ou plus"])!.values()]).toEqual([[null, 10_000], [10_000, 20_000], [20_000, null]]);
  expect(columnLimits(["moins de 10 000", "ne sait pas"])).toBeNull();
});

it("reads “none, 1, 2 or more” as numbers, and leaves ranges and words as they are", () => {
  expect([...wholeNumbers(["aucune", "1", "2 ou plus"])!.values()]).toEqual([0, 1, 2]);
  expect(wholeNumbers(["1 pièce", "2 pièces", "3 pièces ou plus"])).not.toBeNull();
  for (const cells of [["15 à 29 ans", "30 ans ou plus"], ["gas", "oil"], ["1", "1 or more"]]) expect(wholeNumbers(cells)).toBeNull();
});

it("leaves out titles, notes, totals and empty columns, and counts the lines left out", () => {
  const { cells, leftOut } = readCells("Homes in 2024\n\nHome;;Heating;Households;Total\nflat;;all electric;10;30\nflat;;\"gas; shared\";20;30\nAll homes;;gas;30;30\nSource: a survey");
  expect(cells).toEqual([["Home", "Heating", "Households"], ["flat", "all electric", "10"], ["flat", "gas; shared", "20"]]);
  expect(leftOut).toBe(3);
  // The first line of a table with limits has no lowest one, and the only column of figures stays
  expect(readCells("from,to,count\n,10,3\n10,,4\n").cells).toHaveLength(3);
  expect(readCells("Home\tTotal\nflat\t3\nhouse\t4").cells[0]).toEqual(["Home", "Total"]);
});

it("writes a table with a column for each case as one line for each case", () => {
  const crossed = readCells("Income\tFlat\tHouse\nlow\t1\t2\nhigh\t3\t4").cells;
  expect(isCrossed(crossed)).toBe(true);
  expect(isCrossed(readCells("Home\tHeating\tShare\nflat\tgas\t40\nflat\toil\t60").cells)).toBe(false);
  expect(isCrossed(readCells("from\tto\tcount\n1\t2\t40\n2\t3\t60").cells)).toBe(false);
  expect(writeCsv(inLines(crossed, "Home, 2024", "Figures"))).toBe('Income,"Home, 2024",Figures\nlow,Flat,1\nlow,House,2\nhigh,Flat,3\nhigh,House,4\n');
});
