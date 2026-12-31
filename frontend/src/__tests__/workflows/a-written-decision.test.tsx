// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What a user writes about a decision: it is not lost, and nothing breaks the form. */

import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import type { Decision, WrittenDecision } from "@/api/types";
import { loadScenario } from "@/utils/storage";
import type { Draft } from "@/utils/written-decision";
import serverAnswers from "../fixtures/server-answers.json";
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
