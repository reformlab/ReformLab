// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What a user writes about a decision: it is not lost, and nothing breaks the form. */

import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import type { Decision, WrittenDecision } from "@/api/types";
import { say } from "@/language";
import { newScenario } from "@/utils/scenario";
import { loadScenario, storeScenario } from "@/utils/storage";
import type { Draft } from "@/utils/written-decision";
import serverAnswers from "../fixtures/server-answers.json";
import { text } from "../mock-library";
import { answer, button, click, openApp } from "../open-app";

const solar = serverAnswers["GET /api/decisions"].decisions.find(({ id }) => id === "solar_panels") as unknown as Decision;
/** The server reads what the user wrote. */
const read = ({ written }: { written: Draft }) => ({
  ...solar, id: written.id, name: written.name, written, problems: {},
  options: written.options!.map(({ id, name, price, aid }) => ({ id, way: null, name, values: price ? { price } : {}, aid: aid ? { state: aid } : {} })),
  parameters: written.values.map((value) => ({ ...solar.parameters.find(({ name }) => name === "small_aid")!, ...value })),
});

const type = (label: string | RegExp, value: string, i = 0) => { fireEvent.change(screen.getAllByLabelText(label)[i], { target: { value } }); };
const main = () => screen.getByRole("main");
const price = () => screen.getByLabelText("Price");
const keep = async () => {
  await waitFor(() => { expect(button("Keep this decision")).toBeEnabled(); });
  await click("Keep this decision");
};
const fill = async (name: string) => {
  type("Name", name);
  type("Share who choose it each year today", "1");
  type("Price", "15000");
  type("Sold in addition when all options cost 10% less", "20");
  for (let left = screen.queryAllByRole("button", { name: /^No source/ }); left.length > 0; left = screen.queryAllByRole("button", { name: /^No source/ })) await userEvent.click(left[0]);
};
const write = async (name: string) => {
  await click("Write a decision");
  await fill(name);
  await keep();
};
const scenarios = async (action: string | RegExp) => { await click("Scenarios"); await click(action); };
const saveAs = async (name: string) => { await click("Scenarios"); type("Name of this scenario", name); await click(/^(Save|Replace)$/); };
const own = () => loadScenario()!.ownDecisions as Draft[];
const priceOf = (decision: WrittenDecision | undefined) => (decision as Draft | undefined)?.values.find(({ name }) => name.endsWith("_price"))?.value;

beforeEach(() => { answer({ ...serverAnswers, "GET /api/results": [], "POST /api/decisions": read }); });

describe("a decision kept in a scenario", () => {
  it("without any policy, is only replaced after a question, and can be saved", async () => {
    await openApp("#run");
    await write("Heat pump");
    for (const other of ["New scenario", "Try the example"]) {
      await scenarios(other);
      expect(screen.getByRole("dialog")).toHaveTextContent("the decisions you wrote");
      await click("Keep them");
      expect(own().map(({ name }) => name)).toEqual(["Heat pump"]);
    }
    await click("Scenarios");
    type("Name of this scenario", "Mine");
    await click("Save");
    await scenarios("New scenario");
    await waitFor(() => { expect(own()).toEqual([]); });
    await scenarios(/^Mine/);
    await waitFor(() => { expect(own().map(({ name }) => name)).toEqual(["Heat pump"]); });
  });

  it("is not said to be saved once it changed", async () => {
    await openApp("#policies");
    await click("Add Carbon tax, kept by the State");
    await click(/^Step 3/);
    await write("Heat pump");
    await click("Scenarios");
    type("Name of this scenario", "Mine");
    await click("Save");
    await click(/^Step 1/);
    expect(main()).toHaveTextContent('Saved with the scenario "Mine"');

    await click(/^Step 3/);
    await click("Change Heat pump");
    type("Price", "12345");
    await keep();
    await click(/^Step 1/);
    expect(main()).toHaveTextContent("Not saved");
    await scenarios("New scenario");
    await click("Lose them and continue");
    await scenarios(/^Mine/);
    await waitFor(() => { expect(priceOf(own()[0])).toBe(15000); });
  });
});

it("a copy takes the place of its original in the run, with its aid, and gives it back", async () => {
  await openApp("#policies");
  await click("Aid for a purchase");
  await click("Add Aid: solar panels");
  await click(/^Step 3/);
  const cheaper = async (value: string) => {
    await click("Copy Solar panels");
    type("Price", value);
    type("Source: Price", "A quote");
    await keep();
  };
  const inRun = () => {
    const { policies, settings } = loadScenario()!;
    return { on: settings.decisions, aids: policies.map(({ name, parameters }) => [say(name), parameters.decision, parameters.changes]) };
  };
  const changes = { small_aid: 1000, large_aid: 1000 };

  await cheaper("8000");
  expect(main()).toHaveTextContent("It replaces “Solar panels” in this run, with its aid.");
  expect(inRun()).toEqual({ on: [own()[0].id], aids: [["Aid: solar panels (copy)", own()[0].id, changes]] });
  expect(screen.getByRole("checkbox", { name: "Solar panels" })).not.toBeChecked();

  // Another copy takes the place of the first one
  await cheaper("7000");
  expect(inRun()).toMatchObject({ on: [own()[1].id], aids: [["Aid: solar panels (copy)", own()[1].id, changes]] });

  await userEvent.click(screen.getByRole("checkbox", { name: "Solar panels" }));
  expect(inRun()).toEqual({ on: ["solar_panels"], aids: [["Aid: solar panels", "solar_panels", changes]] });
});

it("is deleted with its aid and its drafts, after a question that says so", async () => {
  await openApp("#run");
  await write("Heat pump");
  await click("Write a decision");
  await fill("Water tank");
  const who = within(screen.getByRole("region", { name: "Who chooses" }));
  await userEvent.click(who.getByText("Add a condition"));
  await userEvent.click(who.getByRole("button", { name: "after the decision “Heat pump”" }));
  await userEvent.click(within(screen.getByRole("region", { name: "Who chooses" })).getAllByRole("checkbox")[1]);
  await keep();
  await click("Copy Heat pump");
  type("Price", "9000");
  await click("Close");
  await click("Give an aid: Heat pump");
  type(/, Aid of the State$/, "4000");
  await click(/^Step 3/);

  await click("Delete Heat pump");
  expect(screen.getByRole("group", { name: "Delete Heat pump" }))
    .toHaveTextContent("Delete, with its aid of step 1 and what you started to write from it? “Water tank” comes after it, and will no longer be possible.");
  answer({ "POST /api/decisions": ({ written }: { written: Draft }) =>
    ({
      ...read({ written }), populations: [], who: text(`Households with “${Object.keys(written.who!).join(", ")}” = Pump`),
      problems: { "fr-types-2019": text(`The population has no ${Object.keys(written.who!).join(", ")}`) },
    }) });
  await click("Delete");
  const { policies, ownDecisions, settings, drafts } = loadScenario()!;
  expect([policies, ownDecisions.map(({ name }) => name), settings.decisions, drafts]).toEqual([[], ["Water tank"], [ownDecisions[0].id], undefined]);
  await waitFor(() => { expect(main()).toHaveTextContent("“Water tank” is not possible: it comes after a decision that is no longer in this scenario. Change who chooses."); });
  expect(main()).not.toHaveTextContent(/_taken|Pump/);
  await click("Change Water tank");
  expect(screen.getByRole("region", { name: "Who chooses" })).toHaveTextContent("after a decision that is no longer in this scenario");
  expect(screen.getByRole("dialog")).not.toHaveTextContent(/_taken|option_1/);
});

it("an aid higher than the price is said beside it", async () => {
  await openApp("#run/write");
  type("Price", "4000");
  type("Aid of the State today", "5000");
  expect(screen.getByRole("group", { name: "Option 1" })).toHaveTextContent("This aid is higher than the price: the run will be refused.");
  type("Aid of the State today", "4000");
  expect(screen.queryByText(/^This aid is higher/)).not.toBeInTheDocument();
});

describe("what is typed about a decision", () => {
  it("is found again after Escape and after a reload, until the user starts again", async () => {
    const page = await openApp("#run");
    await click("Write a decision");
    await fill("Heat pump");
    await userEvent.keyboard("{Escape}");
    await click("Write a decision (draft)");
    expect(price()).toHaveValue("15000");
    page.unmount();

    await openApp("#run/write");
    expect(price()).toHaveValue("15000");
    expect(screen.getByRole("dialog")).toHaveTextContent("You had started this decision: here it is as you left it.");
    await click("Start again");
    await click("Keep");
    expect(price()).toHaveValue("15000");
    await click("Start again");
    await click("Replace");
    expect(price()).toHaveValue("");
    await click("Close");
    expect(button("Write a decision")).toBeInTheDocument();
  });

  it("is only replaced by another start after a question", async () => {
    await openApp("#run/write");
    await fill("Heat pump");
    const from = screen.getByLabelText("Start from");
    from.focus();
    await userEvent.selectOptions(from, "Solar panels (copy)");
    await click("Keep");
    expect(from).toHaveFocus();
    expect(from).toHaveDisplayValue("An empty decision");
    expect(price()).toHaveValue("15000");
    await userEvent.selectOptions(from, "Solar panels (copy)");
    await click("Replace");
    expect(screen.getByLabelText("Name")).toHaveValue("Solar panels (copy)");
    // Nothing was typed since: nothing to ask
    await userEvent.selectOptions(from, "An empty decision");
    expect(price()).toHaveValue("");
  });

  it("of one already kept is a draft of this one only", async () => {
    await openApp("#run");
    await write("Heat pump");
    await click("Change Heat pump");
    type("Price", "12345");
    await click("Close");
    expect(priceOf(own()[0])).toBe(15000);
    await click("Copy Heat pump");
    expect(price()).toHaveValue("15000");
    await click("Close");
    await click("Change Heat pump (draft)");
    expect(price()).toHaveValue("12345");
    await keep();
    expect(priceOf(own()[0])).toBe(12345);
    expect(button("Change Heat pump")).toBeInTheDocument();
  });

  it("stays in its scenario, and is only lost after a question", async () => {
    await openApp("#run");
    await write("Heat pump");
    await saveAs("Version A");
    await saveAs("Version B");
    await click("Change Heat pump");
    type("Price", "9999");
    await click("Close");
    await scenarios(/^Version A/);
    expect(screen.getByRole("dialog")).toHaveTextContent("the decision you started to write");
    await click("Keep them");
    await saveAs("Version B");

    await scenarios(/^Version A/);
    await click(/^Step 3/);
    await click("Change Heat pump");
    expect(price()).toHaveValue("15000");
    await click("Close");
    await scenarios(/^Version B/);
    await click(/^Step 3/);
    await click("Change Heat pump (draft)");
    expect(price()).toHaveValue("9999");
  });
});

it("an aid never applies to the decision of another scenario: the run waits, and says what to do", async () => {
  const page = await openApp("#run");
  await write("Oil heating");
  await click("Give an aid: Oil heating");
  type(/, Aid of the State$/, "4000");
  const { policies } = loadScenario()!;
  page.unmount();
  storeScenario({ ...newScenario(), populationId: "fr-types-2019" });
  const set = { name: "Oil aid", description: "", policy_count: 1, policies };
  answer({ "GET /api/portfolios": [set], "GET /api/portfolios/Oil%20aid": set });

  await openApp("#run");
  await write("Pool");
  await click(/^Step 1/);
  await click("Open saved policies");
  await click(/^Oil aid/);
  await screen.findByRole("article", { name: "Aid: oil heating" });
  const why = "“Aid: oil heating” is for a decision that is not in this scenario";
  expect(main()).toHaveTextContent(why);
  await click(/^Step 3/);
  expect(main()).toHaveTextContent(why);
  expect(button("Run the simulation")).toBeDisabled();
  expect(main()).not.toHaveTextContent("On because of an aid of step 1.");
});

it("a mistake is said beside what the user typed", async () => {
  await openApp("#run/write");
  await fill("");
  const places = {
    name: () => screen.getByLabelText("Name").closest("label")!.nextElementSibling,
    "options.1.name": () => screen.getByRole("group", { name: "Option 1" }),
  };
  for (const [where, place] of Object.entries(places)) {
    answer({ "POST /api/decisions": () => Response.json({ what: text("It cannot be used"), why: text(`Wrong ${where}`), fix: text("Correct it"), where }, { status: 422 }) });
    type("Price", String(where.length));
    await waitFor(() => { expect(place()).toHaveTextContent(`Wrong ${where}. Correct it.`); });
    expect(screen.getAllByText(/^Wrong/)).toHaveLength(1);
    expect(button("Keep this decision")).toBeDisabled();
  }
});

it("the keyboard stays in the form, and never loses its place", async () => {
  answer({ "GET /api/runs/group-columns?population_id=fr-types-2019": {
    rows: 1680, columns: [{ name: "cars", meaning: text("Number of cars"), values: [0, 1], labels: {} }, { name: "dwelling", meaning: text("House or flat"), values: ["house", "flat"], labels: {} }],
  } });
  await openApp("#run/write");
  const form = within(screen.getByRole("dialog"));
  const name = screen.getByLabelText("Name");
  expect(name).toHaveFocus();
  await userEvent.tab({ shift: true });
  while (document.activeElement !== button("Close")) await userEvent.tab({ shift: true });
  await userEvent.tab({ shift: true });
  expect(screen.getByRole("dialog")).toContainElement(document.activeElement as HTMLElement);
  await userEvent.tab();
  expect(button("Close")).toHaveFocus();

  // What was used goes away, the place stays
  const [first, second] = form.getAllByPlaceholderText("Source");
  await userEvent.click(form.getAllByRole("button", { name: /^No source/ })[0]);
  expect(first).toHaveFocus();
  expect(second).toHaveValue("");
  const who = within(form.getByRole("region", { name: "Who chooses" }));
  await userEvent.click(who.getByText("Add a condition"));
  await userEvent.click(await who.findByRole("button", { name: "House or flat" }));
  expect(who.getByRole("checkbox", { name: "house" })).toHaveFocus();
  expect(who.getAllByRole("group")).toHaveLength(2); // the condition, and the list to add another one
  await userEvent.click(who.getByRole("button", { name: "Remove the condition on House or flat" }));
  expect(who.getByText("Add a condition")).toHaveFocus();
  const [bills] = form.getAllByRole("button", { name: /^Added to the bills/ });
  bills.focus();
  await userEvent.keyboard("{Enter}");
  expect(bills).not.toBeInTheDocument();
  await userEvent.tab();
  expect(form.getByRole("group", { name: "Do nothing" })).toContainElement(document.activeElement as HTMLElement);
  await userEvent.keyboard("{Escape}");
  expect(document.body).not.toHaveFocus();
});

it("says who chooses in words, even when the population chosen cannot take it", async () => {
  answer({ "GET /api/runs/group-columns?population_id=fr-types-2019": {
    rows: 1680, columns: [{ name: "dwelling", meaning: text("House or flat"), values: ["house", "flat"], labels: {} }],
  } });
  storeScenario({ ...newScenario(), populationId: "fr-foyers-2019", ownDecisions: [{ ...solar.written, id: "own_roof", name: "Roof" }] });
  await openApp("#run");
  await click("Change Roof");
  const who = screen.getByRole("region", { name: "Who chooses" });
  expect(await within(who).findByRole("group", { name: /^House or flat/ })).toBeVisible();
  expect(who).toHaveTextContent("The population chosen cannot take this decision. The conditions offered are those of “French households from published tables, 2019”.");
});

it("the next step has the focus once the button that opened it is gone", async () => {
  await openApp("#population");
  await userEvent.click(within(screen.getByRole("article", { name: /from published tables/ })).getByRole("button", { name: "Choose" }));
  await click(/^Next/);
  await screen.findByRole("heading", { name: "Run the simulation" });
  expect(main()).toContainElement(document.activeElement as HTMLElement);
});

describe("a file", () => {
  const send = async (content: string) => {
    await userEvent.selectOptions(screen.getByLabelText("Start from"), "A file (JSON)");
    await userEvent.upload(screen.getByLabelText("A file (JSON)"), 
      Object.assign(new File([content], "decision.json", { type: "application/json" }), { text: async () => content })); // jsdom has no text()
  };

  it("with a mistake is refused in the words of the server, and the form stays as it was", async () => {
    await openApp("#run/write");
    type("Name", "Heat pump");
    answer({ "POST /api/decisions": () => Response.json({ what: text("The decision 'Panels' cannot be used"), why: text("'price' has no 'source'"), fix: text("Correct it"), where: "values.1" }, { status: 422 }) });
    await send(JSON.stringify({ id: "panels", name: "Panels", values: [{ name: "share" }, { name: "price" }] }));
    await click("Replace");
    expect(await screen.findByText("'price' has no 'source' (values, no. 2)")).toBeInTheDocument();
    expect(screen.getByLabelText("Name")).toHaveValue("Heat pump");

    // The mistake of a file does not stay under the next one
    await send("not JSON");
    await click("Replace");
    expect(await screen.findByText("It holds no decision written in JSON")).toBeInTheDocument();
    expect(screen.queryByText(/has no 'source'/)).not.toBeInTheDocument();
    answer({ "POST /api/decisions": read });
    await send(JSON.stringify(solar.written));
    await click("Replace");
    await waitFor(() => { expect(screen.getByLabelText("Name")).toHaveValue("Solar panels"); });
    expect(screen.queryByText("It holds no decision written in JSON")).not.toBeInTheDocument();
  });
});
