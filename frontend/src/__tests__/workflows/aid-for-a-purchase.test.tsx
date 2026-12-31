// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * An aid for a purchase, from its amount to its results, and a decision that the user writes. The run sent here, 1,000 EUR
 * on solar panels, is replayed on the real server by tests/acceptance/test_screen_answers.py, which records `aid-answers`.
 */

import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it } from "vitest";

import type { Decision, Offer, WrittenDecision } from "@/api/types";
import { say } from "@/language";
import { loadScenario } from "@/utils/storage";
import aidAnswers from "../fixtures/aid-answers.json";
import aidRun from "../fixtures/aid-run.json";
import serverAnswers from "../fixtures/server-answers.json";
import { mockRun, text } from "../mock-library";
import { answer, button, click, openApp, sentTo } from "../open-app";

const PANELS = "Aid: solar panels";
const type = (label: string | RegExp, value: string) => { fireEvent.change(screen.getByLabelText(label), { target: { value } }); };
const main = () => screen.getByRole("main");
const add = async () => {
  await openApp("#policies");
  await click("Aid for a purchase");
  await click(`Add ${PANELS}`);
};
const chooseTypes = async () => {
  await click(/^Step 2/);
  await userEvent.click(within(screen.getByRole("article", { name: /from published tables/ })).getByRole("button", { name: "Choose" }));
};
/** The run as it was sent last. */
const run = () => sentTo("POST /api/runs").at(-1) as { decisions: (string | WrittenDecision)[]; policies: { extra_params: { changes: unknown } }[] };

const cost = (price: number, aid: number) => ({ price, aid: { state: aid }, bill: null });
const OFFERS: Offer[] = [
  { decision: "solar_panels", way: "", option: "nothing", deciders: 16e6, share: 0.99375, today: { price: null, aid: {}, bill: null }, with_policies: { price: null, aid: {}, bill: null } },
  { decision: "solar_panels", way: "", option: "small", deciders: 16e6, share: 0.00192, today: cost(9000, 0), with_policies: cost(9000, 1000) },
  { decision: "solar_panels", way: "", option: "large", deciders: 16e6, share: 0.00433, today: cost(16000, 0), with_policies: cost(16000, 1000) },
];

const solar = serverAnswers["GET /api/decisions"].decisions.find(({ id }) => id === "solar_panels") as unknown as Decision;
interface Written extends WrittenDecision {
  options: Record<string, unknown>[];
  values: { name: string; value: unknown; source: unknown }[];
}
/** The server reads what the user wrote. An option that they added has the values of another one. */
const read = ({ written }: { written: Written }): Decision => ({
  ...solar, id: written.id, name: written.name as Decision["name"], written,
  options: written.options.map((option, i) => solar.options[i] ?? { id: option.id, way: null, name: option.name, values: { price: option.price }, aid: { state: option.aid } } as Decision["options"][number]),
  parameters: [...solar.parameters, ...written.values.slice(solar.parameters.length).map((value) => ({ ...solar.parameters.find(({ name }) => name === "small_aid")!, ...value } as Decision["parameters"][number]))],
});

beforeEach(() => { answer({ ...serverAnswers, "GET /api/results": [], "POST /api/runs/options": OFFERS, "POST /api/decisions": read }); });

it("a user gives 1,000 euros for solar panels, and reads what it costs, what it brings and who receives it", async () => {
  await add();
  const small = within(screen.getByRole("rowgroup", { name: "Small installation, 3 kWp" }));
  expect(await small.findAllByText("€9,000")).toHaveLength(2);
  expect(small.getByRole("row", { name: /^Aid of the State/ })).toHaveTextContent("€0");
  await chooseTypes();
  await click(/^Step 3/);
  type("Last year", "2026");
  // The aid turns its decision on by itself
  expect(screen.getByRole("checkbox", { name: "Solar panels" })).toBeChecked();
  expect(main()).toHaveTextContent("On because of an aid of step 1.");
  answer({ ...aidAnswers, "POST /api/runs": aidAnswers["GET /api/results/run-1"] });
  await click("Run the simulation");
  expect(run()).toEqual(aidRun);

  await waitFor(() => { expect(main()).toHaveTextContent("Cost for the State in 2026€108 Mfrom €106 M to €113 M"); });
  expect(main()).toHaveTextContent("More purchases in 2026+4,800from +2,400 to +9,500");
  expect(main()).toHaveTextContent("So a household that would have taken another one is counted too.");
  expect(main()).toHaveTextContent("at most €103 M");
  expect(main()).toHaveTextContent("Cost for the State of each one more€22,566");
  expect(main()).toHaveTextContent("Not verified: ReformLab has no official costing to compare this result with.");
  // An aid makes no winner: nothing is said of incomes
  expect(main().textContent?.match(/gains? income|loses? income|On average in 2026/g)).toBeNull();
  await screen.findByRole("heading", { name: /^Who receives the aid/ });
  const tables = screen.getAllByRole("figure");
  await userEvent.click(within(tables.at(-1)!).getByRole("button", { name: "Show the figures" }));
  expect(within(tables.at(-1)!).getAllByRole("row")).toHaveLength(11);
});

it("an aid is written in euros or as a part of the price, for all or by tenth", async () => {
  await add();
  const amount = `Small installation, 3 kWp, Aid of the State`;
  await userEvent.selectOptions(screen.getByLabelText(`Unit: ${amount}`), "% of the price");
  type(amount, "20");
  await click(`Put back the value of today: Large installation, 6 kWp, Aid of the State`);
  await userEvent.selectOptions(screen.getByLabelText(`The same for all or not: ${amount}`), "one for each tenth");
  type(`${amount}, Tenth 10`, "0");
  await chooseTypes();
  await click(/^Step 3/);
  expect(main()).toHaveTextContent(/Aid for 3 kWp: by tenth: 20% · .* · 0% of “Price of 3 kWp, installed” instead of €0/);
  answer({ "POST /api/runs": aidAnswers["GET /api/results/run-1"] });
  await click("Run the simulation");
  expect(run().policies[0].extra_params.changes).toEqual({
    small_aid: { value: [20, 20, 20, 20, 20, 20, 20, 20, 20, 0], by: "", percent_of: "small_price" },
  });
});

it("an aid is for some households by any column of the population, said in its words", async () => {
  const tenure = { name: "tenure", meaning: text("Owner or tenant"), values: ["owner", "private tenant"], labels: { owner: text("owner"), "private tenant": text("private tenant") } };
  answer({ "GET /api/runs/group-columns?population_id=fr-types-2019": { rows: 1680, columns: [tenure] } });
  await openApp("#population");
  await chooseTypes();
  await click(/^Step 1/);
  await click("Aid for a purchase");
  await click(`Add ${PANELS}`);
  const amount = "Small installation, 3 kWp, Aid of the State";
  await userEvent.selectOptions(screen.getByLabelText(`The same for all or not: ${amount}`), "by owner or tenant");
  type(`${amount}, owner`, "0");
  await click(/^Step 3/);
  expect(main()).toHaveTextContent(/Aid for 3 kWp: owner: €0 · private tenant: €1,000 instead of €0/);
  answer({ "POST /api/runs": aidAnswers["GET /api/results/run-1"] });
  await click("Run the simulation");
  expect(run().policies[0].extra_params.changes).toMatchObject({ small_aid: { value: { owner: 0, "private tenant": 1000 }, by: "tenure" } });

  // Another population can say it otherwise: some households would have no amount
  answer({ "GET /api/runs/group-columns?population_id=fr-types-2019": { rows: 1680, columns: [{ ...tenure, values: ["owner", "tenant"] }] } });
  await click(/^Step 1/);
  await waitFor(() => { expect(main()).toHaveTextContent("The population does not have these groups of households"); });
  await click(/^Step 3/);
  await waitFor(() => { expect(main()).toHaveTextContent("“Aid: solar panels” depends on groups that this population does not have"); });
  expect(button("Run the simulation")).toBeDisabled();
});

it("a decision that the population cannot take is shown with its reason, and with those that can", async () => {
  await add();
  await click(/^Step 2/);
  await userEvent.click(within(screen.getByRole("article", { name: /by standard of living/ })).getByRole("button", { name: "Choose" }));
  expect(main()).toHaveTextContent(/“Solar panels” is not possible with this population\. .*Possible with: French households from published tables/);
  await click(/^Step 3/);
  expect(button("Run the simulation")).toBeDisabled();
});

it("a user writes a decision from a copy: a value, an option and a condition, then gives it an aid", async () => {
  const shown: string[] = [];
  Element.prototype.scrollIntoView = function scroll() { shown.push(this.getAttribute("aria-label") ?? within(this as HTMLElement).getByRole("checkbox").id); };
  await openApp("#population");
  answer({ "GET /api/runs/group-columns?population_id=fr-types-2019": {
    rows: 1680, columns: [{ name: "surface_band", meaning: text("Surface"), values: ["small", "large"], labels: { small: text("under 60 m²"), large: text("60 m² or more") } }],
  } });
  await chooseTypes();
  await click(/^Step 3/);
  await userEvent.click(screen.getByRole("checkbox", { name: "Solar panels" }));
  await click("Copy Solar panels");
  const editor = within(screen.getByRole("dialog"));
  type("Name", "Panels or balcony kit");

  // The source of the old price does not hold for the new one
  const small = within(editor.getByRole("group", { name: "Small installation, 3 kWp" }));
  fireEvent.change(small.getByLabelText("Price"), { target: { value: "8000" } });
  expect(small.getByLabelText("Source: Price")).toHaveValue("");
  expect(editor.getByRole("status")).toHaveTextContent("Fill in the boxes marked in red.");
  fireEvent.change(small.getByLabelText("Source: Price"), { target: { value: "Quote of December 2026" } });

  await userEvent.click(editor.getByRole("button", { name: "Add an option" }));
  fireEvent.change(editor.getAllByLabelText("Name of the option").at(-1)!, { target: { value: "Balcony kit" } });
  const kit = within(editor.getByRole("group", { name: "Balcony kit" }));
  fireEvent.change(kit.getByLabelText("Share who choose it each year today"), { target: { value: "0.5" } });
  fireEvent.change(kit.getByLabelText("Price"), { target: { value: "700" } });
  for (let left = kit.queryAllByRole("button", { name: /^No source/ }); left.length > 0; left = kit.queryAllByRole("button", { name: /^No source/ })) await userEvent.click(left[0]);
  await userEvent.click(kit.getByText("Add a condition"));
  await userEvent.click(kit.getByRole("button", { name: "Surface" }));
  expect(kit.getByRole("alert")).toHaveTextContent("Tick at least one value.");
  await userEvent.click(kit.getByLabelText("under 60 m²"));
  await waitFor(() => { expect(editor.getByRole("status")).toHaveTextContent(/^This decision can be used with: French households from published tables/); });
  await userEvent.click(editor.getByRole("button", { name: "Keep this decision" }));

  // A copy takes the place of its original
  expect(await screen.findByRole("checkbox", { name: "Panels or balcony kit" })).toBeChecked();
  expect(main()).toHaveTextContent("It is part of the scenario, and turned on.");
  expect(screen.getByRole("checkbox", { name: "Solar panels" })).not.toBeChecked();
  await click("Give an aid: Panels or balcony kit");
  type("Balcony kit, Aid of the State", "200");
  expect(shown).toEqual([`decision-${loadScenario()!.ownDecisions[0].id}`, "Aid: panels or balcony kit"]); // on a phone, both are far down
  await click(/^Step 3/);
  answer({ "POST /api/runs": aidAnswers["GET /api/results/run-1"] });
  await click("Run the simulation");
  const [written, ...others] = run().decisions as Written[];
  expect(others).toEqual([]);
  expect(written.name).toBe("Panels or balcony kit");
  const option = written.options.at(-1)!;
  expect(option).toMatchObject({ name: "Balcony kit", only_if: { surface_band: ["small"] } });
  const value = (name: unknown) => written.values.find((one) => one.name === name);
  expect(value(option.price)).toMatchObject({ value: 700, source: "No source: an assumption." });
  expect(value("small_price")).toMatchObject({ value: 8000, source: "Quote of December 2026" });
  expect(run().policies[0].extra_params.changes).toMatchObject({ [option.aid as string]: 200 });
});

it("two populations describe the same decision: the aid is for the one that says what the options cost", async () => {
  await openApp("#policies");
  await click("Aid for a purchase");
  await click("Add Aid: car");
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  // Energy suppliers pay for a number of certificates: it is not to be typed as an aid in euros
  const card = within(screen.getByRole("region", { name: "Policies of this scenario" }));
  expect(within(card.getByRole("rowgroup", { name: "New car, electric" })).getAllByRole("textbox").map((box) => box.getAttribute("aria-label")))
    .toEqual(["New car, electric, Aid of the State, income under the ceiling", "New car, electric, Aid of the State, income above the ceiling"]);
  expect(card.getByRole("row", { name: /^Energy certificates given for a new electric car/, hidden: true })).toHaveTextContent("MWh cumac");
  await click(/^Step 2/);
  const deciles = within(screen.getByRole("article", { name: /by standard of living/ }));
  const why = "“Car” is not possible with this population. It does not say there what this policy changes. Possible with: French households from published tables, 2019.";
  expect(deciles.getByText(why)).toBeInTheDocument();
  expect(within(screen.getByRole("article", { name: /from published tables/ })).queryByText(/is not possible/)).not.toBeInTheDocument();
  expect(deciles.getByRole("button", { name: "Choose" })).toBeDisabled();

  // The other way round: the population first
  await click(/^Step 1/);
  await click("Remove Aid: car");
  await click(/^Step 2/);
  await userEvent.click(within(screen.getByRole("article", { name: /by standard of living/ })).getByRole("button", { name: "Choose" }));
  await click(/^Step 1/);
  await click("Aid for a purchase");
  expect(main()).toHaveTextContent(why);
  expect(button("Add Aid: car")).toBeDisabled();
});

it("what if the State paid for heat pumps again? Each of the two answers is one click away, with its amounts", async () => {
  await openApp("#policies");
  await click("Aid for a purchase");
  expect(button("Add Aid: heating system of houses on gas or oil")).toBeEnabled();
  await click("Add Heat pumps: back to the aid before 11 December 2026");
  const changes = (name: string) => (loadScenario()!.policies.find((policy) => say(policy.name) === name)!.parameters.changes);
  const state_aid = { "very modest": 5000, modest: 4000, intermediate: 3000, higher: 0 };
  expect(changes("Heat pumps: back to the aid before 11 December 2026"))
    .toEqual({ state_aid, fixed_certificates: { "very modest": 0, modest: 0, intermediate: 0, higher: 0 } });
  // Eight amounts are too many for a title
  expect(screen.getByRole("banner")).not.toHaveTextContent("cumac");
  // Each group is beside its own change, and the one that does not change is not said
  await click(/^Step 3/);
  expect(main()).toHaveTextContent(/Aid of the State for a heat pump: very modest incomes: €5,000 instead of €0 · modest incomes: €4,000 instead of €0 · intermediate incomes: €3,000 instead of €0(?! · higher)/);
  expect(main()).toHaveTextContent(/intermediate incomes: 0\sMWh cumac instead of 690\sMWh cumac/);
  await click(/^Step 1/);
  await click("Aid for a purchase");
  await click("Remove Heat pumps: back to the aid before 11 December 2026");
  await click("Add Heat pumps: the State pays again");
  expect(changes("Heat pumps: the State pays again")).toEqual({ state_aid });

  // The prices are only for homes on gas or oil: that the population has others prevents nothing
  const values = ["district", "electricity", "gas", "oil"];
  const heating = { name: "heating", meaning: text("Heating energy"), values, labels: Object.fromEntries(values.map((one) => [one, text(one)])) };
  answer({ "GET /api/runs/group-columns?population_id=fr-types-2019": { rows: 200_000, columns: [heating] } });
  await chooseTypes();
  await click(/^Step 1/);
  await waitFor(() => { expect(screen.getByLabelText("The same for all or not: Price of an air to water heat pump, work included")).toHaveTextContent("by heating energy"); });
  expect(main()).not.toHaveTextContent("does not have these groups");
  await click(/^Step 3/);
  expect(main()).not.toHaveTextContent("depends on groups");
  expect(button("Run the simulation")).toBeEnabled();
});

it("step 1 opens the window to write a decision, once", async () => {
  await openApp("#policies");
  await click("Aid for a purchase");
  await click("Write the decision in step 3");
  expect(await screen.findByRole("dialog")).toHaveAccessibleName("Write a decision");
  await click("Close");
  expect(window.location.hash).toBe("#run");
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});

it("a refusal of the server appears beside the value that it is about", async () => {
  await openApp("#run");
  answer({ "POST /api/decisions": () => Response.json({ what: text("Refused"), why: text("It is below zero"), fix: text("Give a price"), where: "values.2" }, { status: 422 }) });
  const [, , wrong] = (solar.written as unknown as { values: { name: string }[] }).values;
  expect(wrong.name).toBe("small_price");
  await click("Copy Solar panels");
  const alert = await within(screen.getByRole("dialog")).findByRole("alert");
  expect(alert).toHaveTextContent("It is below zero. Give a price.");
  expect(alert.closest("fieldset")).toHaveAccessibleName("Small installation, 3 kWp");
  expect(button("Keep this decision")).toBeDisabled();
});

it("two runs with different aids are read side by side", async () => {
  answer({ ...aidAnswers, "GET /api/results": [mockRun({ run_id: "one", portfolio_name: "One" }), mockRun({ run_id: "two", portfolio_name: "Two" })] });
  await openApp("#results");
  for (const box of await screen.findAllByRole("checkbox")) await userEvent.click(box);
  const line = (await screen.findByRole("rowheader", { name: "Cost for the State in 2026" })).closest("tr")!;
  expect(within(line).getAllByRole("cell").map((cell) => cell.textContent)).toEqual(Array(2).fill("€108 Mfrom €106 Mto €113 M"));
});
