// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What the page that makes a population writes, one rule at a time. The whole page: make-a-population.test.tsx. */

import { beforeEach, describe, expect, it } from "vitest";

import recorded from "@/__tests__/fixtures/making-answers.json";
import type { PopulationInputs, TableColumn } from "@/api/types";
import { setLanguage } from "@/language";
import { newReading, propose } from "../table-reading";
import {
  columnsOf, emptyPopulation, emptySource, type Inputs, inputsOf, isComplete, lacking, linkOf, notShown, numberNamed, type Role, sent, type TableRead,
  withAmount, withLink, withNumber, withOrder, withoutAmount, withoutTable, withTable,
} from "../written-population";

const COLUMNS = recorded["GET /api/populations/columns?unit=household"] as TableColumn[];
const EXAMPLE = inputsOf(recorded["GET /api/populations/example"] as PopulationInputs);
const SOURCE = { ...emptySource([]), title: "A survey", url: "https://example.org" };
const INCOMES = "Income\tFlat\tHouse\nunder 20,000\t2000\t1000\n20,000 or more\t1000\t3000";
const AREAS = "Home\tArea\tShare\nflat\tsmall\t70\nflat\tlarge\t30\nhouse\tsmall\t20\nhouse\tlarge\t80";

/** A table added as the page proposes, but for the columns said here. */
function add(inputs: Inputs, text: string, roles: Record<number, Role> = {}, more: Partial<TableRead> = {}): Inputs {
  const { toName } = propose(newReading(text), inputs, COLUMNS, more.file);
  const said = { ...newReading(text), roles, names: Object.fromEntries(toName.map((place) => [place, "Home"])) };
  const { about, ...proposed } = propose(said, inputs, COLUMNS, more.file);
  return withTable(inputs, { ...proposed, year: about, source: SOURCE, aside: false, ...more }, COLUMNS)!.inputs;
}
/** A table opened again, then kept as it is. */
function open(inputs: Inputs, file: string): Inputs {
  const { reading } = inputs.pasted![file];
  const { about, lines, ...proposed } = propose(reading, inputs, COLUMNS, file);
  return withTable(inputs, { ...proposed, file, year: about, source: SOURCE, aside: false, pasted: { reading, lines } }, COLUMNS)!.inputs;
}
const rolesOf = (text: string) => propose(newReading(text), emptyPopulation(), COLUMNS).roles;
const steps = ({ description }: Inputs) => description.steps;
const step = (inputs: Inputs, column: string) => steps(inputs).find((one) => Object.values(one)[0] === column);

let homes: Inputs;
beforeEach(() => {
  setLanguage("en");
  homes = add(emptyPopulation(), INCOMES);
});

describe("a table", () => {
  it("that counts households by income and home gives the homes, then the incomes of each home", () => {
    expect(steps(homes)).toEqual([
      { add: "home", tables: ["income_by_home.csv"] },
      { add: "income", tables: ["income_by_home.csv"], shape: "logistic" },
    ]);
    expect(homes.tables["income_by_home.csv"]).toBe("from,to,home,count\n,20000,Flat,2000\n,20000,House,1000\n20000,,Flat,1000\n20000,,House,3000\n");
    // It also says how many households there are, with its source. A number that the user gave is not replaced
    expect(numberNamed(homes.description, "all_households")).toMatchObject({ value: 7000, source: { en: "A survey: total of income_by_home.csv" } });
    const own = withNumber(emptyPopulation(), "all_households", { value: 5 });
    expect(numberNamed(add(own, INCOMES).description, "all_households")?.value).toBe(5);
    // A table in % says nothing of that
    expect(numberNamed(add(emptyPopulation(), "Home\tHouseholds\nflat\t40\nhouse\t60").description, "all_households")?.value).toBeNull();
  });

  it("can be in euros a month or in thousands", () => {
    const monthly = add(emptyPopulation(), "Income\tHouseholds\nunder 1,500\t3\n1,500 or more\t4", {}, { times: 12 });
    expect(monthly.tables["income.csv"]).toBe("from,to,count\n,18000,3\n18000,,4\n");
  });

  it("uses the words of the other tables, whatever their capitals", () => {
    const next = add(homes, AREAS);
    expect(next.tables["area_by_home.csv"]).toBe("home,area,share\nFlat,small,70\nFlat,large,30\nHouse,small,20\nHouse,large,80\n");
    expect(step(next, "area")).toEqual({ add: "area", tables: ["area_by_home.csv"] });
  });

  it("by income asks for the class of each household first: equal groups, or ranges", () => {
    const groups = add(homes, "Tenth\tCars\tShare\n1\tnone\t60\n1\t1 or more\t40\n2\tnone\t20\n2\t1 or more\t80");
    expect(steps(groups).slice(2)).toEqual([{ rank: "tenth_2_equal_groups", of: "income", into: 2 }, { add: "cars", tables: ["cars_by_tenth_2_equal_groups.csv"] }]);
    expect(groups.tables["cars_by_tenth_2_equal_groups.csv"]).toBe("tenth_2_equal_groups,cars,share\n1,0,60\n1,1,40\n2,0,20\n2,1,80\n");
    expect(groups.description.values).toEqual({ cars: { 0: "none", 1: "1 or more" } });
    const ranges = add(homes, "Income\tHeating\tShare\nunder 30,000\tgas\t60\nunder 30,000\toil\t40\n30,000 or more\tgas\t20\n30,000 or more\toil\t80");
    expect(steps(ranges)[2]).toMatchObject({ of: "income", classes: { "under 30,000": 0, "30,000 or more": 30_000 } });
  });

  it("of means gives an amount, and the energy that its heading names", () => {
    const next = add(homes, "Home\tAverage gas (m³)\nflat\t500\nhouse\t1,400");
    expect(steps(next)[2]).toEqual({ amount: "energy_natural_gas", means: ["energy_natural_gas_by_home.csv"] });
    expect(next.tables["energy_natural_gas_by_home.csv"]).toBe("home,mean\nFlat,500\nHouse,1400\n");
  });

  it("has one column of figures, and its numbers of persons are a characteristic", () => {
    expect(rolesOf("Number of persons\tHouseholds\n1\t40\n2\t60\n3 or more\t10")).toEqual(["new", "count"]);
    expect(rolesOf("Number of persons\tHouseholds\n1\t40\n2\t60")).toEqual(["new", "count"]);
    expect(rolesOf("Home\tNumber\tShare\nflat\t1200\t40\nhouse\t1800\t60")).toEqual(["new", "count"]); // the same thing twice
    // One cell without a figure does not change what the column is
    expect(rolesOf("Heating\tcount\ngas\t10\noil\t20\nwood\tsecret")).toEqual(["new", "count"]);
  });

  it("of standards of living does not give the incomes: they are divided by the consumption units", () => {
    const roles = (heading: string) => rolesOf(`${heading}\tMénages\nmoins de 15 000 €\t40\n15 000 € ou plus\t60`);
    expect(roles("Revenu disponible du ménage")).toEqual(["limits:income", "count"]);
    expect(roles("Niveau de vie")).toEqual(["limits:", "count"]);
  });

  it("kept aside only checks", () => {
    const next = add(add(homes, AREAS), AREAS, {}, { aside: true });
    expect(steps(next).at(-1)).toEqual({ check: "area", tables: ["area_by_home_2.csv"] });
    expect(columnsOf(next.description)).toEqual(["home", "income", "area"]);
  });

  it("goes after those that it reads, in whatever order they are given", () => {
    const first = add(emptyPopulation(), AREAS, { 0: "new" });
    expect(lacking(first)).toEqual(["home"]);
    const both = add(first, INCOMES);
    expect(lacking(both)).toEqual([]);
    expect(columnsOf(both.description)).toEqual(["home", "area", "income"]);
    expect(both.tables["income_by_home.csv"]).toContain(",20000,flat,2000"); // the words of the first table
  });

  it("can be changed: its step keeps its options, and its file its name", () => {
    const text = EXAMPLE.tables["heating.csv"].replace("40", "41");
    const next = add(EXAMPLE, text, {}, { file: "heating.csv", source: EXAMPLE.description.sources[0] });
    expect(next.tables["heating.csv"]).toBe(text);
    expect(next.description).toEqual(EXAMPLE.description);
  });

  it("read again and kept as it is changes nothing", () => {
    for (const [file, text] of Object.entries(EXAMPLE.tables)) {
      const aside = file === "persons_heating.csv";
      expect(add(EXAMPLE, text, {}, { file, aside, source: EXAMPLE.description.sources[0] })).toEqual(EXAMPLE);
    }
  });

  it("that gives two characteristics still gives them when it is opened again", () => {
    const text = "Home\tHeating\tHouseholds\nflat\tgas\t2000\nflat\toil\t1000\nhouse\tgas\t1000\nhouse\toil\t3000";
    const lines = [2, 3, 4, 5];
    const kept = add(emptyPopulation(), text, {}, { pasted: { reading: newReading(text), lines } });
    const [file] = Object.keys(kept.tables);
    expect(steps(kept)).toEqual([{ add: "home", tables: [file] }, { add: "heating", tables: [file] }]);
    expect(open(kept, file)).toEqual(kept);
    // Another figure changes the file, and nothing else. So does a table that comes from a file, without its first text
    for (const changed of [text.replace("3000", "4000"), kept.tables[file].replace("3000", "4000")]) {
      const next = add(kept, changed, {}, { file });
      expect(steps(next)).toEqual(steps(kept));
      expect(next.tables[file]).toBe(kept.tables[file].replace("3000", "4000"));
    }
    const incomes = add(homes, INCOMES.replace("3000", "4000"), {}, { file: "income_by_home.csv" });
    expect(steps(incomes)).toEqual(steps(homes));
  });

  it("about all the households goes first by itself, whichever is given first", () => {
    const next = add(homes, "Income\tHouseholds\nunder 20,000\t3000\n20,000 to 40,000\t3000\n40,000 or more\t1000");
    expect(step(next, "income")?.tables).toEqual(["income.csv", "income_by_home.csv"]);
  });

  it("that checks a characteristic waits for the table that gives it", () => {
    const first = add(homes, AREAS, {}, { aside: true });
    expect(lacking(first)).toEqual(["area"]);
    const next = add(first, "Area\tHouseholds\nsmall\t3000\nlarge\t4000");
    expect(lacking(next)).toEqual([]);
    expect(steps(next).map((one) => Object.keys(one)[0])).toEqual(["add", "add", "add", "check"]);
  });

  it("in thousands is written in full, and gives the year of a new population", () => {
    const next = add(emptyPopulation(), "Households in 2023 (in thousands)\nHome\tNumber\nflat\t583.479\nhouse\t1431.139");
    expect(next.tables["home.csv"]).toBe("home,count\nflat,583479\nhouse,1431139\n");
    expect([numberNamed(next.description, "all_households")?.value, next.description.years]).toEqual([2_014_618, [2023]]);
  });

  it("removed takes its step, its number and its source with it", () => {
    const next = withoutTable(EXAMPLE, "heating.csv");
    expect(columnsOf(next.description)).not.toContain("heating");
    expect(numberNamed(next.description, "income_and_heating")).toBeUndefined();
    expect(lacking(next)).toEqual(["heating"]); // the gas and the oil still ask who has them
    expect(withoutTable(homes, "income_by_home.csv").description).toMatchObject({ sources: [], steps: [] });
  });
});

describe("an energy", () => {
  it("is a total to share out, so much for each car, or means by group", () => {
    const total = withAmount(EXAMPLE, "energy_transport_diesel", { by: "total" }, COLUMNS);
    const number = numberNamed(total.description, "energy_transport_diesel_total");
    expect(step(total, "energy_transport_diesel")).toEqual({ amount: "energy_transport_diesel", total: "energy_transport_diesel_total" });
    expect(number).toMatchObject({ value: null, unit: { en: "litres per year" } });
    expect(isComplete(total)).toBe(false);
    const each = withAmount(total, "energy_transport_diesel", { by: "each", multiply: "cars" }, COLUMNS);
    expect(step(each, "energy_transport_diesel")).toEqual({ amount: "energy_transport_diesel", multiply: ["cars"], by: "energy_transport_diesel_each" });
    expect(numberNamed(each.description, "energy_transport_diesel_total")).toBeUndefined(); // nothing reads it any more
    expect(columnsOf(withoutAmount(each, "energy_transport_diesel").description)).toEqual(columnsOf(EXAMPLE.description));
  });
});

describe("a link", () => {
  it("is one among several, and the order of the words is said once", () => {
    const [half, little] = [{ value: 0.5, range: [0.3, 0.7] as [number, number] }, { value: 0.2, range: [0, 0.4] as [number, number] }];
    const both = withLink(withLink(EXAMPLE, { column: "tenure", to: "income" }, half, COLUMNS), { column: "tenure", to: "persons" }, little, COLUMNS);
    const [one, other] = [{ to: "income", strength: "link_income_tenure" }, { to: "persons", strength: "link_persons_tenure" }];
    const order = ["owner", "tenant"];
    expect(step(both, "tenure")?.link).toEqual([{ ...one, order }, other]);
    expect(step(withOrder(both, "tenure", ["tenant", "owner"]), "tenure")?.link).toEqual([{ ...one, order: ["tenant", "owner"] }, other]);
    expect(step(withLink(both, { column: "tenure", to: "income" }, null, COLUMNS), "tenure")?.link).toEqual({ ...other, order });
  });

  const pair = (columns: [string, string]) => linkOf(EXAMPLE, { columns, known: "apart", strength: null });
  it("is written on the one that comes second, with its strength, its range and why it is supposed", () => {
    const link = pair(["persons", "cars"])!;
    const next = withLink(EXAMPLE, link, { value: 0.5, range: [0.3, 0.7] }, COLUMNS);
    expect(step(next, link.column)?.link).toEqual({ to: link.to, strength: `link_${link.to}_${link.column}` });
    const number = numberNamed(next.description, `link_${link.to}_${link.column}`)!;
    expect(Object.keys(number).sort()).toEqual(["assumption", "label", "name", "range", "source", "unit", "value"]);
    expect(number).toMatchObject({ value: 0.5, range: [0.3, 0.7], source: undefined, assumption: { en: "No source: an assumption." } });
    expect(withLink(next, link, null, COLUMNS).description).toEqual(EXAMPLE.description);
  });
  it("of words says their order, and two characteristics in words have none", () => {
    const link = pair(["income", "tenure"])!;
    const next = withLink(EXAMPLE, link, { value: 0.2, range: [0, 0.4] }, COLUMNS);
    expect(step(next, link.column)?.link).toEqual({ to: "income", strength: "link_income_tenure", order: ["owner", "tenant"] });
    expect(pair(["tenure", "heating"])).toBeNull();
  });
});

it("sends words for what the user left empty, and never half a range", () => {
  const { description } = sent(withNumber(withNumber(homes, "all_households", { range: [6000, undefined] }), "x", {}));
  expect(numberNamed(description, "all_households")?.range).toEqual([6000, 7000]);
  expect(numberNamed(sent(homes).description, "all_households")?.range).toEqual({ en: "not given", fr: "non précisé" });
  expect(description.sources[0]).toMatchObject({ published: { en: "not given" }, licence: { en: "not given" } });
});

it("names what a file holds and the page does not show", () => {
  const rules = { ...EXAMPLE.description, rules: [{ that: {} }], steps: [...EXAMPLE.description.steps, { mix: "x", counted: "persons" }] };
  expect(notShown(EXAMPLE.description)).toEqual([]);
  expect(notShown(rules)).toEqual(["mix", "counted", "rules"]);
});
