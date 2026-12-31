// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * A reform of family benefits, from the choice of its values to who gains, on answers of the real server for six families
 * made by hand. The run sent here is replayed on that server by tests/acceptance/test_family_benefits.py, which records
 * `benefits-answers`.
 */

import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it } from "vitest";

import { setLanguage } from "@/language";
import benefitsAnswers from "../fixtures/benefits-answers.json";
import benefitsRun from "../fixtures/benefits-run.json";
import serverAnswers from "../fixtures/server-answers.json";
import { answer, button, click, openApp, sentTo, simulated } from "../open-app";

const KIND = "Family benefits";
const OWN = "Reform of family benefits";
const [TWO_CHILDREN, BABY] = ["Two children, share of the monthly base", "Full amount, share of the monthly base. The other one is half of it"];
const type = (label: string, text: string) => { fireEvent.change(screen.getByLabelText(label), { target: { value: text } }); };
const choose = (population: RegExp) => within(screen.getByRole("article", { name: population })).getByRole("button", { name: /^Cho/ });
const add = async (name: string, kind = KIND) => { await click(kind); await click(`Add ${name}`); };
/** All that one reads on the page. */
const read = () => screen.getByRole("main").textContent;

beforeEach(() => { answer({ ...serverAnswers, "GET /api/results": [] }); });

async function run() {
  await openApp("#policies");
  await add(OWN);
  type(TWO_CHILDREN, "40");
  type(BABY, "20");
  await click(/^Step 2/);
  await userEvent.click(choose(/made-up families/));
  await click(/^Step 3/);
  expect(screen.getByText("The law of 2019, without the reform")).toBeInTheDocument();
  expect(read()).not.toMatch(/household/i);
  answer({ ...benefitsAnswers, "POST /api/runs": benefitsAnswers["GET /api/results/run-1"] });
  await click("Run the simulation");
  await waitFor(() => { expect(read()).toMatch(/Cost to the State/); });
}

it("a user changes two benefits and reads what it costs, who gains, and what each benefit becomes", async () => {
  await run();
  expect(sentTo("POST /api/runs")).toEqual([benefitsRun]);

  const said = screen.getByRole("main");
  expect(said).toHaveTextContent("Cost to the State€1.5 Mfrom €450,000 to €1.5 M");
  expect(said).toHaveTextContent("Families that gain4,000+€396 a year on average");
  expect(said).toHaveTextContent("Families that lose1,000-€70 a year on average");
  expect(said).toHaveTextContent("Not verified: ReformLab has no official costing");
  const paid = within(screen.getByRole("table", { name: "What each benefit costs in a year" }));
  expect(paid.getByRole("row", { name: /^Allocations familiales/ })).toHaveTextContent("€13 M€14 M+€1.8 M (+14.2%)");
  expect(paid.getByRole("row", { name: /^Complément familial/ })).toHaveTextContent("€2.1 M€2.1 M€0");
  expect(said).toHaveTextContent("compare the amounts before the reform with those that the CNAF publishes");
  expect(said).toHaveTextContent("For two children of the same age, 14 or over");
  expect(within(screen.getByLabelText("By")).getAllByRole("option").map((option) => option.textContent))
    .toEqual(["Tenth of families", "Number of children under 21", "Kind of family"]);
});

it("a population far from the published figures says it in one sentence, beside the result", async () => {
  await run();
  const effects = structuredClone(benefitsAnswers["POST /api/indicators/effects"]);
  const about = effects.metadata.family_benefits;
  const gap = { en: "The money paid here is too low.", fr: "La dépense est trop basse ici." };
  answer({ "POST /api/indicators/effects": { ...effects, metadata: { ...effects.metadata, family_benefits: { ...about, gap } } } });
  await click(/^Step 3/);
  await click("Run the simulation");
  await waitFor(() => { expect(read()).toContain(gap.en); });
  expect(read()).not.toContain("compare the amounts before the reform");
  act(() => { setLanguage("fr"); });
  expect(read()?.split(gap.fr)).toHaveLength(2);
});

it("in both languages, the results are those of families, never of households", async () => {
  await run();
  document.querySelectorAll("details").forEach((details) => { details.open = true; });
  for (const look of ["Winners and losers", "Spread", "Number by amount", "State budget", "Effect in euros"]) {
    await userEvent.selectOptions(screen.getByLabelText("Look at"), look);
    await waitFor(() => { expect(screen.queryByText("Loading the chart…")).toBeNull(); });
    act(() => { setLanguage("fr"); });
    expect(read()?.match(/.{0,60}(ménage|foyer|un famille).{0,40}/gi)).toBeNull();
    act(() => { setLanguage("en"); });
    expect(read()?.match(/.{0,60}household(?!_).{0,40}/gi)).toBeNull();
  }
});

it("what the server would refuse is said before the click", async () => {
  await openApp("#policies");
  await add(OWN);
  await click("Carbon tax");
  expect(button("Add Carbon tax, paid back equally")).toBeDisabled();
  expect(screen.getByText("A reform of family benefits is simulated alone: remove what this scenario has first.")).toBeInTheDocument();
  await click(/^Step 2/);
  expect(choose(/tax households/)).toBeDisabled();
  expect(choose(/from published tables/)).toBeDisabled();
  expect(screen.getAllByText(/a reform of family benefits needs families with children/).length).toBeGreaterThan(0);

  await click(/^Step 1/);
  await click(`Remove ${OWN}`);
  await add("Reform of the income tax", "Income tax");
  await click(/^Step 2/);
  expect(choose(/made-up families/)).toBeDisabled();
  expect(screen.getAllByText(/only a reform of family benefits can use it/).length).toBeGreaterThan(0);
});

it("the example keeps its name as long as it has its own values", async () => {
  await openApp("#policies");
  await add("The same family allowances at every income (France)");
  expect(simulated().policies[0].extra_params?.changes).toEqual({ allowance_over_1: 1, allowance_over_2: 1 });
  type("Share paid over the 2nd ceiling", "50");
  expect(simulated().policies[0]).toMatchObject({ name: { en: OWN } });
});
