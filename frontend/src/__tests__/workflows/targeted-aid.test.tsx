// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * An aid or a levy written on the screen without any code, and a tax on a purchase. The runs sent here are replayed on
 * the real server by tests/acceptance/test_screen_answers.py, which records `transfer-answers` and `malus-answers`.
 */

import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it } from "vitest";

import malusAnswers from "../fixtures/malus-answers.json";
import malusRun from "../fixtures/malus-run.json";
import serverAnswers from "../fixtures/server-answers.json";
import transferAnswers from "../fixtures/transfer-answers.json";
import transferRun from "../fixtures/transfer-run.json";
import { answer, button, click, openApp, refused, sentTo } from "../open-app";

const OWN = "Add Your own aid or levy";
const AMOUNT = "How much a year for each household";
const COLUMNS = "GET /api/runs/group-columns?population_id=fr-types-2019";
const type = (label: string | RegExp, value: string) => { fireEvent.change(screen.getByLabelText(label), { target: { value } }); };
const choose = (label: string, option: string) => userEvent.selectOptions(screen.getByLabelText(label), option);
const main = () => screen.getByRole("main");
/** The rules of the only policy, as they were sent last. */
const rules = () => (sentTo("POST /api/runs/concerned").at(-1) as { policies: { extra_params: Record<string, unknown> }[] }).policies[0].extra_params;
/** One click on a column, with the title of the list that it is in. */
const addCondition = async (list: string, column: string) => {
  await userEvent.click(screen.getByLabelText("Add a condition: Who"));
  await userEvent.click(within(screen.getByRole("group", { name: list })).getByRole("button", { name: column }));
};
const write = async () => {
  await openApp("#policies");
  await click("Targeted aid or levy");
  await click(OWN);
  await screen.findByLabelText("Add a condition: Who");
};
const chooseTypes = async () => {
  await click(/^Step 2/);
  await userEvent.click(within(screen.getByRole("article", { name: /from published tables/ })).getByRole("button", { name: "Choose" }));
};
const simulate = async () => {
  await chooseTypes();
  await click(/^Step 3/);
  type("Last year", "2026");
};

beforeEach(() => {
  answer({ ...serverAnswers, "GET /api/results": [], "POST /api/runs/options": [], [COLUMNS]: transferAnswers[COLUMNS], "POST /api/runs/concerned": [2_784_000] });
});

it("a user gives 200 euros to the first three tenths heated with gas, and reads who gains", async () => {
  await write();
  expect(main()).toHaveTextContent("All households, unless you add a condition.");
  expect(main()).toHaveTextContent("Fill in the empty boxes.");
  await addCondition("Some values", "Tenth, by income");
  for (const tenth of ["1", "2", "3"]) await userEvent.click(screen.getByRole("checkbox", { name: tenth }));
  await addCondition("Some values", "Fuel of the heating");
  await userEvent.click(screen.getByRole("checkbox", { name: "gas" }));
  type(AMOUNT, "200");
  expect(await screen.findByText("2.8 million households meet the conditions in 2026, in “French households from published tables, 2019”.")).toBeInTheDocument();
  await simulate();
  expect(main()).toHaveTextContent("Who: Tenth, by income: 1, 2 or 3; and Fuel of the heating: gas");
  answer({ ...transferAnswers, "POST /api/runs": transferAnswers["GET /api/results/run-1"] });
  await click("Run the simulation");
  expect(sentTo("POST /api/runs").at(-1)).toEqual(transferRun);

  await waitFor(() => { expect(main()).toHaveTextContent("Cost of the targeted aid€557 M"); });
  expect(main()).toHaveTextContent("Households who meet the conditions2.8 million");
  expect(main()).toHaveTextContent("On average in 2026, tenths 1 to 3 gain income.");
  expect(main()).toHaveTextContent("Not verified: ReformLab has no official costing to compare this result with.");
});

it("an amount can be calculated from a column, step by step, under a ceiling that depends on another one", async () => {
  await write();
  await addCondition("A minimum or a maximum", "Disposable income before the policy (EUR per year)");
  await choose("Disposable income before the policy (EUR per year): minimum", "no minimum");
  await choose("Disposable income before the policy (EUR per year): maximum", "at most");
  const ceiling = "Disposable income before the policy (EUR per year), at most";
  type(ceiling, "11000");
  await choose(`The same for all or not: ${ceiling}`, "multiplied by…");
  await choose(`The same for all or not: ${ceiling}, multiplied by`, "Consumption units of the household (units)");
  type(AMOUNT, "300");
  await choose("What it is", "A levy, paid each year");
  await waitFor(() => {
    expect(rules()).toEqual({
      who: { income: { at_most: { value: 11_000, times: { column: "consumption_units" } } } }, amount: 300, paid_by: "households",
    });
  });
});

it("what the server refuses in the rules is said beside them, and an amount for some years only is not sent", async () => {
  await write();
  answer({ "POST /api/runs/concerned": refused("No column is called that") });
  type(AMOUNT, "200");
  expect(await screen.findByText(/No column is called that/)).toBeInTheDocument();
  await choose(`The same for all or not: ${AMOUNT}`, "by year");
  type(`${AMOUNT}, 2027`, "");
  await simulate();
  type("Last year", "2030");
  await waitFor(() => { expect(main()).toHaveTextContent(/“Targeted aid”(: fill in the empty boxes| has no number for one of the years)/); });
  expect(button("Run the simulation")).toBeDisabled();
});

it("a tax is added to an option of a decision, and the results say who pays it", async () => {
  await openApp("#population");
  await chooseTypes();
  await click(/^Step 1/);
  await click("Aid or tax on a purchase");
  await click(/^Add Aid or tax: the next car/);
  // The example has an aid and a tax. The aid goes away, and the tax is for some households only
  await click("Remove Electric car, Aid added");
  expect(button("Add an aid of the State: Electric car")).toBeInTheDocument();
  type("Heavy petrol car, Tax added", "3000");
  await userEvent.click(await screen.findByLabelText("Add a condition: Heavy petrol car, Tax added"));
  await userEvent.click(within(screen.getByRole("group", { name: "Some values" })).getByRole("button", { name: "Owner or tenant" }));
  await userEvent.click(screen.getByRole("checkbox", { name: "owner" }));
  await click(/^Step 3/);
  type("Last year", "2026");
  // In the summary of the policy, and under the decision
  expect(main()).toHaveTextContent("Heavy petrol car, tax added: €3,000 (Owner or tenant: owner)");
  await waitFor(() => { expect(main()).toHaveTextContent("Tax added€0€3,000 (Owner or tenant: owner)"); });
  answer({ ...malusAnswers, "POST /api/runs": malusAnswers["GET /api/results/run-1"] });
  await click("Run the simulation");
  expect(sentTo("POST /api/runs").at(-1)).toEqual(malusRun);

  await waitFor(() => { expect(main()).toHaveTextContent(/Tax paid by buyers in 2026€\d/); });
  expect(main()).toHaveTextContent(/More taxed purchases in 2026-\d/);
  expect(main()).toHaveTextContent(/Change in the State budget, before VAT\+€\d|Change in the State budget\+€\d/);
  await screen.findByRole("heading", { name: "Who receives the aid, or pays the tax on purchases?" });
  expect(main()).toHaveTextContent("Below zero: the tax paid on purchases.");
});
