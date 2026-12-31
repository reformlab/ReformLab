// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { expect, it } from "vitest";

import { setLanguage } from "@/language";
import { columnLimits, limitsOf, numberOf, readCsv, readTable, textOfFile, wholeNumbers, writeCsv } from "../read-table";

it.each<[string, "en" | "fr", number | null]>([
  ["1 234,5", "fr", 1234.5], ["1\u202f234,5", "en", 1234.5], ["1,234.5", "fr", 1234.5], ["12,5 %", "en", 12.5], ["€40,000", "en", 40_000], ["−3", "en", -3],
  // The same cell is above a thousand in English, and near one in French
  ["1,234", "en", 1234], ["1,234", "fr", 1.234], ["0,125", "en", 0.125], ["1.234,5", "fr", 1234.5],
  // A figure that may change is one
  ["1 234 (p)", "fr", 1234], ["12*", "en", 12],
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

/** The headings and the lines, each with its place in the text. */
const read = (text: string) => { const { headings, lines } = readTable(text); return [headings.join(" | "), ...lines.map(({ line, cells }) => `${line}: ${cells.join(" | ")}`)]; };

it("keeps apart the title, the notes and the empty columns, and knows the place of each line", () => {
  const text = "Homes in 2024\n\nHome;;Heating;Households\nflat;;all electric;10\nflat;;\"gas; shared\";20\nSource: a survey";
  expect(read(text)).toEqual(["Home | Heating | Households", "4: flat | all electric | 10", "5: flat | gas; shared | 20"]);
  expect(readTable(text).around).toBe("Homes in 2024\nSource: a survey");
  // The first line of a table with limits has no lowest one
  expect(read("from,to,count\n,10,3\n10,,4\n")).toEqual(["from | to | count", "2:  | 10 | 3", "3: 10 |  | 4"]);
});

it("never takes a line of figures for headings, and years or numbers of persons can be headings", () => {
  expect(read("\tHouseholds\nflat\t3\nhouse\t4")[0]).toBe(" | Households");
  expect(read("Households\nflat\t3\nhouse\t4")[0]).toBe(" | Households"); // Chromium leaves the empty heading out
  expect(read("Home\t2017\t2023\nflat\t3\t4")).toEqual(["Home | 2017 | 2023", "2: flat | 3 | 4"]);
  expect(read("Income\t1\t2\t3 or more\nlow\t310\t220\t150")[0]).toBe("Income | 1 | 2 | 3 or more");
  // Without headings, the page asks for them
  expect(read("flat\t3\nhouse\t4")).toEqual([" | ", "1: flat | 3", "2: house | 4"]);
});

it("says which figures are not published, and which lines only have words", () => {
  const { lines, empty } = readTable("Home\tHouseholds\nIn towns\t\nflat\tnd\nhouse\t4");
  expect(empty).toEqual([{ line: 2, words: "In towns" }]);
  expect(lines.map(({ cells }) => cells)).toEqual([["flat", "nd"], ["house", "4"]]);
  expect(readTable("Home\t2017\t2023\nflat\t\t\nhouse\t\t").lines).toEqual([]);
});

it("repeats a word that a spreadsheet writes once above several lines", () => {
  const merged = ["Home | Heating | Households", "2: flat | gas | 3", "3: flat | oil | 4", "4: house | gas | 5"];
  expect(read("Home\tHeating\tHouseholds\nflat\tgas\t3\n\toil\t4\nhouse\tgas\t5")).toEqual(merged);
  expect(read("Home\tHeating\tHouseholds\nflat\tgas\t3\noil\t4\nhouse\tgas\t5")).toEqual(merged); // as Chromium copies it
});

it("reads a file whatever saved it: UTF-8, a French Excel, or a text of Windows", () => {
  const bytes = (...some: number[]) => new Uint8Array(some).buffer;
  expect(textOfFile(new TextEncoder().encode("Propriétaire").buffer as ArrayBuffer)).toBe("Propriétaire");
  expect(textOfFile(bytes(0x50, 0x72, 0x6f, 0x70, 0x72, 0x69, 0xe9, 0x74, 0x80))).toBe("Propriét€");
  expect(textOfFile(bytes(0xff, 0xfe, 0xe9, 0, 0x3b, 0))).toBe("é;");
  expect(textOfFile(bytes(0x50, 0x4b, 3, 4))).toBeNull(); // a workbook
});

it("reads again what it writes", () => {
  const cells = [["Income", "Home, 2024"], ["low", 'a "flat"'], ["", "house"]];
  expect(writeCsv(cells)).toBe('Income,"Home, 2024"\nlow,"a ""flat"""\n,house\n');
  expect(readCsv(writeCsv(cells))).toEqual(cells);
});
