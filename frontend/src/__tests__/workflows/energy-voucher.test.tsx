// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * An energy voucher, from the choice of its values to its results, on answers of the real server. The run sent here,
 * with vouchers twice as high as today, is replayed on that server by tests/acceptance/test_screen_answers.py, which
 * records `voucher-answers`.
 */

import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it } from "vitest";

import { mockPolicy, mockRun, text } from "../mock-library";
import serverAnswers from "../fixtures/server-answers.json";
import paidBackAnswers from "../fixtures/tax-paid-back-answers.json";
import paidBackAndVoucherAnswers from "../fixtures/tax-paid-back-and-voucher-answers.json";
import voucherAnswers from "../fixtures/voucher-answers.json";
import voucherRun from "../fixtures/voucher-run.json";
import { answer, button, click, openApp, sentTo, simulated } from "../open-app";

const VOUCHER = "Energy voucher (chèque énergie)";
const type = (label: string, text: string) => { fireEvent.change(screen.getByLabelText(label), { target: { value: text } }); };
const chosen = () => within(screen.getByRole("region", { name: "Policies of this scenario" }));
const changes = () => simulated().policies[0].extra_params?.changes;
const points = () => within(screen.getByLabelText("Effects compared with")).getAllByRole("option").map((option) => option.textContent);
const add = async () => {
  await openApp("#policies");
  await click("Energy voucher");
  await click(`Add ${VOUCHER}`);
};

const look = async (view: string) => { await userEvent.selectOptions(screen.getByLabelText("Look at"), view); };
/** The lines of the table under the chart. */
const figures = () => within(screen.getByRole("figure")).getAllByRole("row").slice(1).map((row) => [...row.children].map((cell) => cell.textContent));
/** The bars of the State budget and their amounts, without their ranges. */
const bars = async () => {
  await screen.findByRole("heading", { name: /^What does the State receive/ });
  if (screen.queryByRole("button", { name: "Show the figures" })) await click("Show the figures");
  const names = within(screen.getByRole("figure")).getAllByRole("columnheader").map((cell) => cell.textContent ?? "");
  return names.flatMap((name, i) => (/^(Year|Lowest|Highest)/.test(name) ? [] : [[name, figures()[0][i]]]));
};

beforeEach(() => { answer({ ...serverAnswers, "GET /api/results": [] }); });

it("a user doubles the voucher and reads who is entitled, what it costs, and what is known to be wrong", async () => {
  await add();
  type("The same every year", "2");
  await click(/^Step 2/);
  await userEvent.click(within(screen.getByRole("article", { name: /from published tables/ })).getByRole("button", { name: "Choose" }));
  await click(/^Step 3/);
  type("Last year", "2026");
  expect(points()).toEqual(["Today's law: the energy voucher of 2025", "No energy voucher"]);
  expect(screen.getByText(`${VOUCHER}: amounts × 2`)).toBeInTheDocument();
  answer({ ...voucherAnswers, "POST /api/runs": voucherAnswers["GET /api/results/run-1"] });
  await click("Run the simulation");
  expect(sentTo("POST /api/runs")).toEqual([voucherRun]);

  const said = screen.getByRole("main");
  await waitFor(() => { expect(said).toHaveTextContent("Households entitled to the voucher5.1 millionfrom 4.3 million to 5.5 million"); });
  expect(said).toHaveTextContent("On average in 2026, tenths 1 to 4 gain income.");
  expect(said).toHaveTextContent("Compared with today's law, the same in every year simulated: the energy voucher of 2025. The policies replace it.");
  expect(said).toHaveTextContent("Cost of the vouchers€1.5 bnfrom €1.3 bn to €1.6 bn");
  expect(said).toHaveTextContent("Change in the State budget-€755 M");
  expect(said).toHaveTextContent("Households entitled to the voucher5.1 million");
  expect(said).toHaveTextContent("Not verified: ReformLab has no official costing to compare this result with.");
  expect(said).toHaveTextContent("The State sent 4.2 million vouchers in 2025, for 632 million EUR");
  expect(said).toHaveTextContent("Households of tenth 2 entitled to the energy voucher in 2021: 74.5 here, 59.9 published");
  // Who is entitled and who loses, that an average hides
  await click("Show the figures");
  const columns = screen.getAllByRole("columnheader").map((cell) => cell.textContent);
  const shares = ["Entitled to the voucher", "Lose income"].map((name) => figures().slice(0, 3).map((row) => row[columns.indexOf(name)]));
  expect(shares).toEqual([["99%", "60%", "11%"], ["0%", "0%", "0%"]]);
  // Today's vouchers are what the State stops paying
  await look("State budget");
  expect(await bars()).toEqual([["Cost of the vouchers", "-€1.5 bn"], ["Replaced: the energy voucher of 2025", "+€755 M"], ["Change in the State budget", "-€755 M"]]);
  // The words of a carbon tax: this run has none
  expect(said.textContent?.match(/VAT|€0 per tonne|Tax paid/gi)).toBeNull();
});

it("the results say what a move of a ceiling is worth, when the run moves one, and never call a figure of ours published", async () => {
  const effects = voucherAnswers["POST /api/indicators/effects"];
  const [gap] = effects.metadata.energy_voucher.failed_checks;
  const about = {
    ...effects.metadata.energy_voucher,
    precision: text("A move of less than 50 EUR means nothing."),
    failed_checks: [{ ...gap, obtained: 21.8, published: 24.6, ours: true }],
  };
  const moved = { ...effects, metadata: { ...effects.metadata, energy_voucher: about } };
  answer({ ...voucherAnswers, "GET /api/results": [mockRun()], "POST /api/indicators/effects": moved });
  await openApp("#results/run-1");
  expect(await screen.findByText("A move of less than 50 EUR means nothing.")).toBeInTheDocument();
  const said = screen.getByRole("main");
  expect(said).toHaveTextContent("21.8 here, 24.6 in another calculation of ours");
  expect(said).not.toHaveTextContent("24.6 published");
});

const [EFFECTS, RANGE] = ["POST /api/indicators/effects", "POST /api/indicators/sensitivity"] as const;
/** The figures at the top of a run, by name. */
const figure = (name: string) => screen.getAllByText(name)[0].parentElement?.textContent;

it("what a tax gives back is not in the cost of the vouchers", async () => {
  // The screen asks for the range of a run once: each run of these tests has its own number
  answer({ ...paidBackAndVoucherAnswers, "GET /api/results": [mockRun({ run_id: "both" })] });
  const { unmount } = await openApp("#results/both");
  await waitFor(() => { expect(figure("Cost of the vouchers")).toMatch(/^Cost of the vouchers€755 M\s*from €644 M\s+to €809 M$/); });
  expect(figure("Carbon tax given back to households")).toMatch(/€10\.8 bnfrom €10\.\d bn\s+to €11\.\d bn$/);
  expect(figure("Paid to households")).toMatch(/€11\.5 bnfrom €11\.\d bn\s+to €12\.\d bn$/);
  // One bar for each flow, and they add up: 10.8 - 10.8 - 0.8 - 4.8 + 0.8 = -4.8
  await look("State budget");
  expect(await bars()).toEqual([
    ["Paid by households", "+€10.8 bn"], ["Carbon tax given back to households", "-€10.8 bn"], ["Cost of the vouchers", "-€755 M"],
    ["Replaced: the carbon tax already in fuel prices", "-€4.8 bn"], ["Replaced: the energy voucher of 2025", "+€755 M"], ["Change in the State budget", "-€4.8 bn"],
  ]);
  expect(figures()[0]).toEqual(expect.arrayContaining(["-€809 M", "-€644 M"]));
  unmount();

  // One policy pays: its line says it all
  answer({ ...paidBackAnswers, "GET /api/results": [mockRun({ run_id: "tax" })] });
  await openApp("#results/tax");
  expect((await screen.findAllByText("Carbon tax given back to households")).length).toBeGreaterThan(0);
  expect(screen.queryByText("Paid to households")).not.toBeInTheDocument();
  await look("State budget");
  expect((await bars()).map(([name]) => name)).toEqual(["Paid by households", "Carbon tax given back to households", "Replaced: the carbon tax already in fuel prices", "Change in the State budget"]);
  expect(screen.queryByText("Cost of the vouchers")).not.toBeInTheDocument();
});

it("the chart warns that who is entitled by heating is not a result", async () => {
  answer({ ...voucherAnswers, "GET /api/results": [mockRun()] });
  await openApp("#results/run-1");
  const warning = /do not conclude on who is entitled to it in these groups/;
  await screen.findByRole("heading", { name: /^Who gains/ });
  expect(screen.queryByText(warning)).not.toBeInTheDocument();
  await userEvent.selectOptions(screen.getByLabelText("By"), "Fuel of the heating");
  expect(await screen.findByText(warning)).toBeInTheDocument();
});

it("a tax paid back with and without a voucher: only one of them pays for vouchers", async () => {
  const of = (request: typeof EFFECTS | typeof RANGE) => (body: { run_id: string }) =>
    (body.run_id === "without" ? paidBackAnswers : paidBackAndVoucherAnswers)[request];
  answer({
    "GET /api/results": [mockRun({ run_id: "without", portfolio_name: "Without" }), mockRun({ run_id: "with", portfolio_name: "With" })],
    [EFFECTS]: of(EFFECTS), [RANGE]: of(RANGE),
  });
  await openApp("#results");
  for (const box of await screen.findAllByRole("checkbox")) await userEvent.click(box);
  const line = (name: string) => within(screen.getByRole("cell", { name }).closest("tr")!).getAllByRole("cell").slice(1, 3).map((cell) => cell.textContent?.replace("\n", " "));
  expect((await screen.findAllByRole("cell", { name: "Cost of the vouchers" })).length).toBe(1);
  expect(line("Cost of the vouchers")).toEqual(["—", "€755 Mfrom €644 M to €809 M"]);
  const [without, both] = line("Carbon tax given back to households");
  expect(without).toMatch(/^€10\.8 bn/);
  expect(both).toBe(without);
  expect(line("Paid to households").map((text) => text?.slice(0, 8))).toEqual(["€10.8 bn", "€11.5 bn"]);
});

it("a ceiling is changed by hand, is told in words, and one click puts back the law", async () => {
  await add();
  type("4th ceiling", "12 000");
  type("1 person, under the 1st ceiling", "200,5");
  expect(changes()).toEqual({ ceiling_4: 12_000, amount_1_1: 200.5 });
  expect(chosen().getByText(/^4th ceiling: 12,000 instead of 11,000\sEUR per year and consumption unit$/)).toBeInTheDocument();
  expect(button("Step 1: Policy, done")).toHaveTextContent(`${VOUCHER}, amounts × 1 · with other values than the law`);
  await click("Put back the value in force: 1 person, under the 1st ceiling");
  await click("Put back the value in force: 4th ceiling");
  expect(changes()).toEqual({});
});

it.each([["abc"], ["-1"], ["200000"]])("a ceiling of %s is neither saved nor simulated", async (text) => {
  await add();
  expect(button("Save these policies")).toBeEnabled();
  type("4th ceiling", text);
  expect(button("Save these policies")).toBeDisabled();
  await click(/^Step 3/);
  expect(screen.getByText('"4th ceiling": correct this value in step 1.')).toBeInTheDocument();
  expect(button("Run the simulation")).toBeDisabled();
});

it("a voucher is simulated with a carbon tax, and both are compared with the law that they replace", async () => {
  await add();
  expect(button(`Add ${VOUCHER}`)).toBeDisabled();
  expect(screen.getByText(/^This scenario already has this policy/)).toBeInTheDocument();
  await click("Carbon tax");
  await click("Add Carbon tax, paid back equally");
  await click(/^Step 3/);
  expect(points()).toEqual([
    "Today's law: the energy voucher of 2025 and the carbon tax already in fuel prices", "No energy voucher and no carbon tax",
  ]);
  expect(simulated().policies.map(({ policy_type }) => policy_type)).toEqual(["energy_voucher", "carbon_tax"]);
});

it("the values changed in a saved voucher are shown when it is opened", async () => {
  const saved = { ...mockPolicy(VOUCHER, 1), policy_type: "energy_voucher", parameters: { changes: { ceiling_4: 12_000 } } };
  const set = { name: "Mine", description: "", policy_count: 1, policies: [saved] };
  answer({ "GET /api/portfolios": [set], "GET /api/portfolios/Mine": set });
  await openApp("#policies");
  await click("Open saved policies");
  await click(/^Mine/);
  expect(await screen.findByLabelText("4th ceiling")).toHaveValue("12000");
  expect(screen.getByRole("group", { name: "Ceilings of income" })).toBeVisible();
});
