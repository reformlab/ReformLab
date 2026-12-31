// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What the page proposes for tables really published, as a browser copies them: published-tables.json says where. */

import { beforeEach, describe, expect, it } from "vitest";

import recorded from "@/__tests__/fixtures/making-answers.json";
import published from "@/__tests__/fixtures/published-tables.json";
import type { TableColumn } from "@/api/types";
import { setLanguage } from "@/language";
import { textOfTable } from "../pasted-html";
import { newReading, propose, type Reading } from "../table-reading";
import { emptyPopulation } from "../written-population";

const COLUMNS = recorded["GET /api/populations/columns?unit=household"] as TableColumn[];
type Name = Exclude<keyof typeof published, "_about">;

const proposed = (text: string, said: Partial<Reading> = {}) => propose({ ...newReading(text), ...said }, emptyPopulation(), COLUMNS);
const copied = (name: Name, said: Partial<Reading> = {}) => proposed(textOfTable(published[name].html)!, said);
const asText = (name: Name) => proposed(published[name].text);
const linesOf = ({ cells }: ReturnType<typeof propose>) => cells.map((row) => row.join(" | "));
const leftOut = ({ sorted }: ReturnType<typeof propose>) => sorted.leftOut.map(({ words, why }) => `${words}: ${why}`);

beforeEach(() => { setLanguage("fr"); });

describe.each([["with its cells", copied], ["as text only", asText]] as const)("a table copied %s", (_, paste) => {
  it("keeps its first line of figures when its first column has no heading, and asks for the name", () => {
    const table = paste("LOG G2");
    expect(linesOf(table)).toEqual([
      " | Part des ménages en %", "Depuis moins de 2 ans | 12,0", "De 2 à 4 ans | 20,2", "De 5 à 9 ans | 17,6", "De 10 à 19 ans | 19,6", "De 20 à 29 ans | 11,9", "30 ans ou plus | 18,7",
    ]);
    expect([table.toName, table.lacksName]).toEqual([[0], true]);
  });

  it("keeps each heading above its own column", () => {
    const table = paste("LOG G1");
    expect(linesOf(table).slice(1, 3)).toEqual(["Avant 1919 | Maison | 126 667", "Avant 1919 | Appartement | 19 029"]);
    expect(table.cells).toHaveLength(13);
  });

  it("counts each household once: neither the total, nor a part of a line already read", () => {
    const table = paste("LOG T10");
    expect(leftOut(table)).toEqual(["dont d'un logement HLM loué vide: detail", "Ensemble: total"]);
    expect(linesOf(table)[1]).toMatch(/^Propriétaire \| .*1 080 934/);
    expect(table.sorted.wrongTotal).toBeNull(); // 1,630,106 homes, not 1,796,827
  });

  it("reads the details in place of their sum, and says that a case is missing", () => {
    const table = paste("LOG T12");
    expect(leftOut(table)).toEqual(["Au moins une voiture: whole"]);
    expect(linesOf(table).slice(1)).toEqual(["1 voiture | 781 640", "2 voitures ou plus | 655 677"]);
    expect(table.sorted.wrongWhole).toBe(88.2); // the publication does not give those without a car
  });

  it("knows a sum that does not call itself a total", () => {
    expect(leftOut(paste("LOG T8"))).toEqual(["Résidences principales construites avant 2021: total"]);
  });

  it("reads thousands, and the last year", () => {
    const table = paste("parc");
    expect([table.versions.years.at(-1), table.year, table.about, table.counted]).toEqual(["2026", "2026", 2026, 1000]);
    expect(leftOut(table).slice(0, 2)).toEqual(["Individuel: detail", "Collectif: detail"]);
  });
});

it("puts each year above its columns, and reads the one that the user chooses, in numbers or in %", () => {
  expect(linesOf(copied("LOG T10"))[0]).toBe("Statut d'occupation | 2023, Nombre | 2023, Nombre de personnes | 2023, Ancienneté moyenne d'emménagement en année(s)");
  expect(linesOf(copied("LOG T10", { year: "2012" })).slice(0, 2)).toEqual(["Statut d'occupation | 2012, Nombre", "Propriétaire | 961 277"]);
  expect(linesOf(copied("LOG T10", { year: "2012", percent: true })).slice(0, 2)).toEqual(["Statut d'occupation | 2012, %", "Propriétaire | 66,4"]);
  // The text alone does not say where the years go: the page warns
  expect(asText("LOG T10").loose).toEqual(["2012, 2017, 2023"]);
});

it("joins headings on two lines, and does not take persons for households", () => {
  const table = copied("LOG T9");
  expect(table.cells[0]).toEqual(["Ancienneté d'emménagement", "Nombre de ménages", "Population des ménages", "Nombre moyen de pièces par, logement", "Nombre moyen de pièces par, personne"]);
  expect(table.roles).toEqual(["new", "count", "skip", "skip", "skip"]);
});

it("reads a line that the user takes back, leaves out the one that the user refuses, and compares with the total", () => {
  const text = "Statut\tMénages\nPropriétaire\t60\nLocataire\t40\ndont HLM\t10\nEnsemble\t100";
  expect(proposed(text).sorted).toMatchObject({ wrongTotal: null, wrongWhole: null });
  const both = proposed(text, { lines: { 4: true, 2: false } });
  expect(both.lines).toEqual([3, 4]);
  expect(both.sorted.wrongTotal).toEqual({ line: 5, words: "Ensemble", said: 100, sum: 50 });
  expect(leftOut(both)).toEqual(["Propriétaire: user", "Ensemble: total"]);
});

it("compares the cases of each line with its own total", () => {
  expect(proposed("Revenu\tMaison\tAppartement\tTotal\nmoins de 20 000\t1000\t2000\t3000\n20 000 ou plus\t3000\t1000\t4500").sorted.wrongTotal)
    .toEqual({ line: 3, words: "20 000 ou plus", said: 4500, sum: 4000 });
});

it("does not add up means nor rates", () => {
  for (const text of ["Nombre moyen de pièces\nLogement\t2023\nMaison\t5,1\nAppartement\t2,9\nEnsemble\t4,4", "Logement\tTaux de pauvreté en %\nPropriétaire\t6,1\nLocataire\t25,6\nEnsemble\t11,6"]) {
    expect(proposed(text).sorted.wrongTotal).toBeNull();
  }
});

it("tells numbers of persons from figures", () => {
  expect(linesOf(proposed("Logement\tBois\tAutre\nMaison\t60\t40\nAppartement\t30\t70"))[1]).toBe("Maison | Bois | 60");
  expect(proposed("Logement\tPersonnes\tParts\nMaison\t1\t60\nMaison\t2 ou plus\t40").roles).toEqual(["new", "new", "share"]);
  expect(proposed("Personnes\tMaison\n1\t1\n2\t2").roles).toEqual(["new", "count"]);
});

it("reads the years written in a column, and never makes them a characteristic", () => {
  const table = proposed("Année\tStatut\tMénages\n2017\tPropriétaire\t58\n2017\tLocataire\t42\n2023\tPropriétaire\t60\n2023\tLocataire\t40");
  expect(linesOf(table)).toEqual(["Statut | Ménages", "Propriétaire | 60", "Locataire | 40"]);
  expect(table.versions.years).toEqual(["2017", "2023"]);
});

it("tells thousands of euros from thousands of households", () => {
  const amounts = proposed("Revenu (en milliers d'euros)\tMénages\nmoins de 20\t1000\n20 ou plus\t3000");
  expect([amounts.times, amounts.counted]).toEqual([1000, 1]);
  const households = proposed("Ménages (en milliers)\nRevenu mensuel\tNombre\nmoins de 2 000 €\t1000\n2 000 € ou plus\t3000");
  expect([households.times, households.counted]).toEqual([12, 1000]);
});
