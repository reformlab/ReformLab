// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * A reform of the income tax, from the choice of its values to what it costs, on answers of the real server. The run
 * sent here is replayed on that server by tests/computation/test_income_tax_reform.py, which records `reform-answers`.
 */

import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it } from "vitest";

import reformAnswers from "../fixtures/reform-answers.json";
import reformRun from "../fixtures/reform-run.json";
import serverAnswers from "../fixtures/server-answers.json";
import { answer, button, click, openApp, sentTo, simulated } from "../open-app";

const CUT = "Income tax cut of 2020 (France)";
const TAX = "Carbon tax, paid back equally";
const OWN = "Reform of the income tax";
const [THRESHOLD, RATE] = ["Start of the 1st taxed band", "Rate of the 1st taxed band"];
const field = (label: string) => screen.getByLabelText<HTMLInputElement>(label);
const type = (label: string, text: string) => { fireEvent.change(field(label), { target: { value: text } }); };
const changes = () => simulated().policies[0].extra_params?.changes;
/** Add a policy of step 1, after the kind it belongs to. */
const add = async (name: string, kind = "Income tax") => { await click(kind); await click(`Add ${name}`); };
const choose = (population: RegExp) => within(screen.getByRole("article", { name: population })).getByRole("button", { name: /^Cho/ });

beforeEach(() => { answer({ ...serverAnswers, "GET /api/results": [] }); });

it("a user runs the cut of 2020 and reads what it costs, who gains, and how far this is from the official costing", async () => {
  await openApp("#policies");
  await add(CUT);
  await click(/^Step 2/);
  await userEvent.click(choose(/tax households/));
  await click(/^Step 3/);
  expect(screen.getByText(/^2019 only/)).toBeInTheDocument();
  answer({ ...reformAnswers, "POST /api/runs": reformAnswers["GET /api/results/run-1"] });
  await click("Run the simulation");
  expect(sentTo("POST /api/runs")).toEqual([reformRun]);

  const said = screen.getByRole("main");
  await waitFor(() => { expect(said).toHaveTextContent("Cost to the State€5.5 bnfrom €5.2 bn to €5.6 bn"); });
  expect(said).toHaveTextContent("Tax households that gain17.9 million+€307 a year on average");
  expect(said).toHaveTextContent("Tax households that lose82,000-€44 a year on averageNot real: they come from an assumption.");
  expect(said).toHaveTextContent("Official costing: €5.04 bn, outside the range. This result is 9% above it. Source: Direction de la législation fiscale");
  // Its charts speak of tax households, by the groups of this population
  expect(await screen.findByText(/^Income with the policies minus income before the reform, in euros per tax household and year/)).toBeInTheDocument();
  expect(within(screen.getByLabelText("By")).getAllByRole("option").map((option) => option.textContent).slice(0, 2))
    .toEqual(["Tenth of tax households", "Single person, couple or widowed person"]);
  await userEvent.selectOptions(screen.getByLabelText("Look at"), "State budget");
  expect(await screen.findByText(/compared with the situation before the reform/)).toBeInTheDocument();
  // The words of another policy, except in the title of a table of INSEE
  expect(said.textContent?.match(/VAT|carbon tax|validated|(?<!tax )household(?!s together)/gi)).toBeNull();
});

it("a value is changed in the unit of a person, is marked, and one click puts back the law", async () => {
  await openApp("#policies");
  await add(OWN);
  expect(field(RATE)).toHaveValue("14");
  type(RATE, "12,5");
  type(THRESHOLD, "10 500");
  expect(changes()).toEqual({ first_rate: 0.125, first_threshold: 10_500 });
  type(THRESHOLD, "10064");
  await click(`Put back the value in force: ${RATE}`);
  expect(field(RATE)).toHaveValue("14");
  expect(changes()).toEqual({});
  expect(screen.queryByRole("button", { name: /^Put back/ })).not.toBeInTheDocument();
});

it("the cut of 2020 keeps its name and its source as long as it has its own values", async () => {
  await openApp("#policies");
  await add(CUT);
  const { source } = simulated().policies[0].extra_params as { source: string };
  expect(source).toBeTruthy();
  type(RATE, "10");
  expect(simulated().policies[0]).toMatchObject({ name: { en: OWN } });
  expect(simulated().policies[0].extra_params?.source).toBeUndefined();
  type(RATE, "11");
  expect(simulated().policies[0]).toMatchObject({ name: { en: CUT }, extra_params: { source } });
});

it("values are typed with their unit, and a separator that can be read two ways is refused with both readings", async () => {
  await openApp("#policies");
  await add(OWN);
  type(RATE, "12 %");
  type(THRESHOLD, "10 500 €");
  expect(changes()).toEqual({ first_rate: 0.12, first_threshold: 10_500 });
  expect(field(THRESHOLD)).toHaveValue("10 500 €");
  type(THRESHOLD, "10.500");
  expect(screen.getByRole("alert")).toHaveTextContent("Unclear: write 10500 or 10.5");
  expect(changes()).toEqual({ first_rate: 0.12, first_threshold: null });
});

const cut = serverAnswers["GET /api/templates"].templates.find(({ name }) => name.en === CUT);
it.each([
  ["of the user", { en: OWN, fr: "Réforme de l'impôt sur le revenu" }, { changes: { first_rate: 0.12, first_threshold: 10_500 }, source: "" }, "12"],
  ["of a template", cut?.name, { changes: cut?.default_policy.changes, source: cut?.default_policy.source }, "11"],
])("a saved reform %s is marked as modified only while a value differs", async (_whose, name, parameters, rate) => {
  // As the server gives back a saved set: without the empty parameters of the template
  const policy = { name, policy_type: "tax_benefit", rate_schedule: {}, parameters };
  const set = { name: "First band", description: "", policy_count: 1, policies: [policy] };
  answer({ "GET /api/portfolios": [set], "GET /api/portfolios/First%20band": set });
  const title = () => screen.getByRole("button", { name: /^Step 1/ }).textContent;
  await openApp("#policies");
  await click("Open saved policies");
  await click(/^First band/);
  await screen.findByLabelText(RATE);
  type(RATE, "13");
  expect(title()).toContain("First band (modified)");
  type(RATE, rate);
  expect(title()).toContain("First band");
  expect(title()).not.toContain("modified");
});

it("the help and the columns of a table to send are those of tax households", async () => {
  const help = () => screen.getByText("Help").closest("aside")?.textContent;
  await openApp("#policies");
  await add(TAX, "Carbon tax");
  await click(/^Step 3/);
  expect(help()).toMatch(/heating/);
  await click(/^Step 1/);
  await click(`Remove ${TAX}`);
  await add(CUT);
  await click(/^Step 3/);
  expect(help()).toMatch(/Results kept on the server/);
  expect(help()).not.toMatch(/cars|heating/);

  await click(/^Step 2/);
  await click("Upload your own table");
  const dialog = within(screen.getByRole("dialog"));
  expect(await dialog.findByRole("table", { name: "One row per tax household, with these columns:" })).toBeInTheDocument();
  expect(dialog.getByRole("row", { name: /^situation/ })).toHaveTextContent("Who declares: single, couple or widowed, one of these valuesRequired");
  expect(dialog.queryByRole("row", { name: /^energy_/ })).toBeNull();
});

it.each([
  ["nothing changed", "14", "The reform changes nothing yet: give a new value in step 1."],
  ["a value that cannot be read", "abc", `"${RATE}": correct this value in step 1.`],
  ["a value out of its bounds", "110", `"${RATE}": correct this value in step 1.`],
])("a reform with %s is not run", async (_what, text, why) => {
  await openApp("#policies");
  await add(OWN);
  type(RATE, text);
  await click(/^Step 3/);
  expect(screen.getByText(why)).toBeInTheDocument();
  expect(button("Run the simulation")).toBeDisabled();
});

it("what the server would refuse is said before the click: with another policy, or with the wrong population", async () => {
  await openApp("#policies");
  await add(TAX, "Carbon tax");
  await click("Income tax");
  expect(button(`Add ${CUT}`)).toBeDisabled();
  expect(screen.getByText(/^A reform of the income tax is simulated alone/)).toBeInTheDocument();
  await click(/^Step 2/);
  expect(choose(/tax households/)).toBeDisabled();
  await userEvent.click(choose(/from published tables/));

  await click(/^Step 1/);
  await click(`Remove ${TAX}`);
  await add(CUT);
  await click("Carbon tax");
  expect(button(`Add ${TAX}`)).toBeDisabled();
  await click(/^Step 3/);
  expect(screen.getByText(/needs tax households\. Choose another one in step 2\.$/)).toBeInTheDocument();
});
