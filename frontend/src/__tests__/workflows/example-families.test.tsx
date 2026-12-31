// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Example families, on the answers of the real server: see tests/acceptance/test_example_families.py. */

import { act, fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";

import { saveCsv } from "@/utils/save-file";
import answers from "../fixtures/families-answers.json";
import request from "../fixtures/families-request.json";
import { answer, button, click, late, openApp, refused, sentTo } from "../open-app";

vi.mock("@/utils/save-file", async (original) => ({ ...(await original<object>()), saveCsv: vi.fn() }));

const COMPUTE = "POST /api/families";
const family = (rank: number) => within(screen.getByRole("group", { name: `Family ${rank}` }));
const type = (field: HTMLElement, value: string) => { fireEvent.change(field, { target: { value } }); };
const choose = async (label: string, option: string) => { await userEvent.selectOptions(await screen.findByLabelText(label), option); };
const rows = () => within(screen.getByRole("region", { name: "What a family receives and pays" })).getAllByRole("row")
  .map((row) => [...row.children].map((cell) => cell.textContent));

beforeEach(() => { answer(answers); });

/** What `families-request.json` holds: a couple as the screen gives it, and a disabled pensioner who works. */
async function describeTwo() {
  await click("Add a family like the last one");
  const two = family(2);
  await userEvent.click(two.getByRole("button", { name: "Remove the second adult" }));
  type(two.getByLabelText("Age"), "62");
  type(two.getByLabelText("Gross wage, a month"), "900");
  type(two.getByLabelText("Gross retirement pension, a month"), "600");
  await userEvent.click(two.getByRole("checkbox"));
  type(two.getByLabelText("Ages of the children"), "");
  await userEvent.selectOptions(two.getByLabelText("Home"), "Housed for free");
  await choose("Benefit or tax", "Activity bonus");
  type(screen.getByLabelText("Amount for one person, before earnings"), "700");
  await choose("Curve", "by number of children");
}

it("computes the families that the user describes, and shows each amount before and after the change of the law", async () => {
  await openApp();
  await click("Look at one family");
  expect(await screen.findByText(/^A family that you describe.*Scale of November 2026\. The minimum wage is €1,867\.02 gross a month\.$/)).toBeInTheDocument();
  await describeTwo();
  await click("Compute");

  expect(await screen.findByRole("table")).toBeInTheDocument();
  expect(sentTo(COMPUTE)).toEqual([request]);
  const shown = rows();
  expect(shown[0]).toEqual(["Euros a month", "Family 1two adults of 40 and 40, 2 children of 4 and 8, private tenant", "Family 2one adult of 62, housed for free"]);
  expect(shown).toContainEqual(["Activity bonus", "€587.45", "€716.07", "+€128.62", "€0.00*", "€0.00", "€0.00"]);
  expect(shown).toContainEqual(["Disability allowance (AAH)", "€0.00", "€0.00", "€0.00", "€435.07*", "€435.07", "€0.00"]);
  expect(shown.at(-1)).toEqual(["Disposable income", "€2,551.20", "€2,679.82", "+€128.62", "€1,747.51*", "€1,747.51", "€0.00"]);
  expect(shown.map(([name]) => name)).not.toContain("Minimum income (RSA)"); // neither receives it, before or after

  expect(screen.getByText(/^Family 1: verified\./)).toBeInTheDocument();
  expect(screen.getByText(/^Family 2: the amounts with \* were never compared.*The reason: a pension, a disability with .* and a home without a rent\.$/)).toBeInTheDocument();
  expect(screen.getByText(/^After a change of the law, no amount is verified/)).toBeInTheDocument();
  expect(screen.getByRole("note")).toHaveTextContent("Family 2: the disability allowance is 327.07 to 435.07 EUR a month and can be up to 108.00 EUR a month lower along the curve.");
});

it("draws the curve of the amount that the user chooses, a chart for each family, and gives the table as a file", async () => {
  await openApp("#families");
  await describeTwo();
  await click("Compute");
  expect(await screen.findByRole("heading", { name: "Disposable income: how does it change with the number of children?" })).toBeInTheDocument();
  expect(screen.queryByRole("option", { name: "Kept out of one more euro" })).not.toBeInTheDocument(); // only for a wage
  await choose("Show", "Family allowances");
  const title = "Family allowances: how does it change with the number of children?";
  const chart = screen.getByRole("group", { name: `${title} Family 1` });
  expect(screen.getByRole("group", { name: `${title} Family 2` })).toBeInTheDocument();
  expect(chart.querySelectorAll(".recharts-scatter-line path")).toHaveLength(2); // the law in force, and the changed one

  await click("Table as CSV");
  const [lines, name] = vi.mocked(saveCsv).mock.lastCall!;
  expect(name).toBe("reformlab-families");
  expect(lines).toHaveLength(4);
  expect(lines[1]).toMatchObject({
    family: 1, adult_1_wage: 1867.02, children: "4 8", home: "tenant", rent: 700, law: "bonus_base=700",
    activity_bonus_eur_per_month: 716.07, disposable_income_eur_per_month: 2679.82, not_compared: "all", scale: "2026-11",
  });
});

it("shows a tax with a minus sign, so that the lines add up to the disposable income", async () => {
  const { described } = answers[COMPUTE];
  answer({ [COMPUTE]: { ...answers[COMPUTE], described: { ...described, income_tax: [100, 0], income_tax_after: [80, 0] } } });
  await openApp("#families");
  await describeTwo();
  await click("Compute");
  await screen.findByRole("table");
  expect(rows()).toContainEqual(["Income tax", "-€100.00", "-€80.00", "+€20.00", "€0.00*", "€0.00", "€0.00"]);
});

it("sends nothing while a value cannot be read, or is outside its limits", async () => {
  await openApp("#families");
  await screen.findByLabelText("Ages of the children");
  type(screen.getByLabelText("Ages of the children"), "4 and a half");
  expect(screen.getByText("Write whole ages, such as 4, 8")).toBeInTheDocument();
  expect(button("Compute")).toBeDisabled();
  type(screen.getByLabelText("Ages of the children"), "4 and 8, 12");
  expect(button("Compute")).toBeEnabled();

  type(screen.getByLabelText("Rent, a month"), "700 a month");
  expect(button("Compute")).toBeDisabled();
  type(screen.getByLabelText("Rent, a month"), "700");
  await choose("Benefit or tax", "Minimum income (RSA)");
  type(screen.getByLabelText("Amount for one person"), "-5");
  expect(button("Compute")).toBeDisabled();
  await click(/^Put back/);
  await click("Compute");
  expect(sentTo(COMPUTE)).toMatchObject([{ changes: {}, families: [{ children: [4, 8, 12], rent: 700 }] }]);
});

it("says why the server refuses, and keeps what is on screen", async () => {
  answer({ [COMPUTE]: refused("At 22, a person is not a child here", 422) });
  await openApp("#families");
  type(await screen.findByLabelText("Ages of the children"), "4, 22");
  await click("Compute");
  expect(await screen.findByText("At 22, a person is not a child here")).toBeInTheDocument();
  expect(screen.getByLabelText("Ages of the children")).toHaveValue("4, 22");
  type(screen.getByLabelText("Ages of the children"), "4");
  expect(screen.queryByText("At 22, a person is not a child here")).not.toBeInTheDocument();
});

it("says when the answer is older than the families, and finds both again after a visit elsewhere", async () => {
  const slow = late(answers[COMPUTE]);
  answer({ [COMPUTE]: slow.answer });
  await openApp("#families");
  await describeTwo();
  await click("Compute");
  expect(button("Computing: about ten seconds")).toBeDisabled();
  // The user goes elsewhere before the answer
  await click("Step 1: Policy");
  await slow.come();
  await click("Example families");
  expect(await screen.findByRole("table")).toBeInTheDocument();
  expect(screen.queryByRole("status")).not.toBeInTheDocument();

  type(family(1).getByLabelText("Rent, a month"), "650");
  expect(screen.getByRole("status")).toHaveTextContent("compute again");
  type(family(1).getByLabelText("Rent, a month"), "700");
  expect(screen.queryByRole("status")).not.toBeInTheDocument();
});

it("says why the page cannot be opened", async () => {
  answer({ "GET /api/families": refused("The law cannot be read", 500) });
  await openApp("#families");
  expect(await screen.findByText("The law cannot be read")).toBeInTheDocument();
  await act(async () => {});
});
