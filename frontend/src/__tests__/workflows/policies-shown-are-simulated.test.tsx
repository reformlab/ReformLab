// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Step 1 always shows the policies that a run would simulate, and they are never lost without a question. */

import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { PortfolioDetailResponse } from "@/api/types";
import { say } from "@/language";
import { mockPolicy, mockTemplate, text } from "../mock-library";
import { answer, button, click, late, openApp, ratesOf, refused, sentTo, simulated } from "../open-app";
import { loadSavedScenarios } from "@/utils/storage";

const SAVED: PortfolioDetailResponse = {
  name: "Saved set",
  description: "Kept",
  policy_count: 1,
  policies: [mockPolicy("Saved tax", 50)],
};

const scenarioPolicies = () => within(screen.getByRole("region", { name: "Policies of this scenario" }));
/** What step 1 shows, written as `ratesOf` does. */
const shown = () => scenarioPolicies().queryAllByRole("article").map((card) =>
  `${card.getAttribute("aria-label")} €${within(card).getByLabelText<HTMLInputElement>("2026").value}`).join(", ");
const expectShown = async (policies: string, name: string) => {
  await waitFor(() => { expect(shown()).toBe(policies); });
  expect(ratesOf(simulated().policies)).toBe(policies);
  expect(say(simulated().portfolio_name)).toBe(name);
};
const openSet = async (name = /^Saved set/) => { await click("Open saved policies"); await click(name); };
const scenarios = async (action: string | RegExp) => {
  // In a browser a click gives the focus, which the window gives back when it closes. In jsdom the panels prevent it.
  act(() => { button("Scenarios").focus(); });
  await click("Scenarios");
  await click(action);
};
const dialog = () => within(screen.getByRole("dialog"));

beforeEach(() => {
  answer({
    "GET /api/templates": { templates: [mockTemplate("Tax A"), mockTemplate("Tax B")] },
    "GET /api/portfolios": [SAVED],
    "GET /api/portfolios/Saved%20set": SAVED,
    "PUT /api/portfolios/Saved%20set": SAVED,
    "DELETE /api/portfolios/Saved%20set": null,
  });
});

describe("the policies of step 1", () => {
  it("are what a run simulates, each with its own name and rates", async () => {
    await openApp("#policies");
    await click("Add Tax A");
    await click("Add Tax A");
    await expectShown("Tax A €44.6, Tax A (2) €44.6", "Tax A, €44.6 to €65 per tonne + Tax A (2), €44.6 to €65 per tonne");
    const second = within(scenarioPolicies().getByRole("article", { name: "Tax A (2)" }));
    fireEvent.change(second.getByLabelText("The same every year"), { target: { value: "55,4" } });
    await expectShown("Tax A €44.6, Tax A (2) €55.4", "Tax A, €44.6 to €65 per tonne + Tax A (2), €55.4 per tonne");
    await click("Remove Tax A");
    await expectShown("Tax A (2) €55.4", "Tax A (2), €55.4 per tonne");
  });

  it("tax the fuels ticked, at least one, and the screen says which", async () => {
    await openApp("#policies");
    await click("Add Tax A");
    const fuel = (name: string) => scenarioPolicies().getByRole("checkbox", { name });
    for (const name of ["motor fuels", "heating oil", "natural gas"]) expect(fuel(name)).toBeChecked();
    await userEvent.click(fuel("heating oil"));
    await userEvent.click(fuel("natural gas"));
    expect(simulated().policies[0].covered_categories).toEqual(["transport_fuel"]);
    expect(button("Step 1: Policy, done")).toHaveTextContent("Tax A, €44.6 to €65 per tonne on motor fuels");
    await userEvent.click(fuel("motor fuels"));
    expect(scenarioPolicies().getByRole("alert")).toHaveTextContent("Tick at least one fuel");
    expect(screen.queryByRole("button", { name: "Step 1: Policy, done" })).not.toBeInTheDocument();
    await click(/^Step 3/);
    expect(screen.getByText('"Tax A" taxes no fuel: tick one in step 1.')).toBeInTheDocument();
    expect(button("Run the simulation")).toBeDisabled();
  });

  it("are brought on screen when they are added", async () => {
    const shown = vi.fn();
    Element.prototype.scrollIntoView = function scroll() { shown(this.getAttribute("aria-label")); };
    await openApp("#policies");
    await click("Add Tax A");
    await click("Add Tax B");
    expect(shown.mock.calls).toEqual([["Tax A"], ["Tax B"]]);
  });

  it("get their form from what the server says of them, whatever their type", async () => {
    const parameters = [{
      name: "ceiling", group: text("Ceilings"), label: text("Highest price"), unit: text("EUR"), percent: false,
      in_force: 47_000, lowest: 0, highest: 100_000, source: "S1",
    }];
    const aid = mockTemplate("Aid", { type: "new_aid", type_name: text("new aid"), law_name: text("the aid of 2025"), parameters, default_policy: { rate_schedule: { "2026": 1 }, changes: {} } });
    answer({ "GET /api/templates": { templates: [mockTemplate("Tax A"), aid] } });
    await openApp("#policies");
    await click("New aid");
    await click("Add Aid");
    expect(button("Add Aid")).toBeDisabled();
    fireEvent.change(screen.getByLabelText("The same every year"), { target: { value: "1,5" } });
    fireEvent.change(screen.getByLabelText("Highest price"), { target: { value: "35000" } });
    expect(simulated().policies[0]).toMatchObject({ policy_type: "new_aid", rate_schedule: { 2026: 1.5 }, extra_params: { changes: { ceiling: 35_000 } } });
    await click(/^Step 3/);
    expect(screen.getByText("Aid: amounts × 1.5")).toBeInTheDocument();
    expect(screen.getByText(/^Highest price: 35,000 instead of 47,000\sEUR$/)).toBeInTheDocument();
    // Nothing here is about a carbon tax
    const starts = within(screen.getByLabelText("Effects compared with")).getAllByRole("option").map((option) => option.textContent);
    expect(starts).toEqual(["Today's law: the aid of 2025", "No new aid"]);
  });

  it("say when they add up, and only ask for it when there are several", async () => {
    answer({ "POST /api/portfolios/validate": { overlaps: [{ policy_indices: [0, 1], description: text("Both tax gas.") }] } });
    await openApp("#policies");
    await click("Add Tax A");
    await click("Add Tax B");
    expect(await screen.findByText("Both tax gas.")).toBeInTheDocument();
    await click("Remove Tax B");
    await waitFor(() => { expect(screen.queryByText("Both tax gas.")).not.toBeInTheDocument(); });
    expect(sentTo("POST /api/portfolios/validate")).toHaveLength(1);
  });

  it("are the ones of a saved set once it is opened, then marked as modified", async () => {
    await openApp("#policies");
    await openSet();
    await expectShown("Saved tax €50", "Saved set");
    fireEvent.change(screen.getByLabelText("2026"), { target: { value: "60" } });
    await expectShown("Saved tax €60", "Saved set (modified)");
    expect(scenarioPolicies().getByText("Saved set (modified)")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("2026"), { target: { value: "50" } });
    await expectShown("Saved tax €50", "Saved set");
  });

  it("stay when the set they come from is deleted, and are then saved nowhere", async () => {
    await openApp("#policies");
    await openSet();
    await click("Open saved policies");
    await click("Delete Saved set");
    await click("Delete");
    await userEvent.keyboard("{Escape}");
    await expectShown("Saved tax €50", "Saved tax, €50 per tonne");
    expect(scenarioPolicies().getByText("Not saved")).toBeInTheDocument();
  });

  it("are the same when the page is opened again, saved or not", async () => {
    const first = await openApp("#policies");
    await openSet();
    await click("Add Tax B");
    first.unmount();
    await openApp("#policies");
    await expectShown("Saved tax €50, Tax B €44.6", "Saved set (modified)");
  });

  it("say why a set cannot be opened, and stay as they are", async () => {
    answer({ "GET /api/portfolios/Saved%20set": refused("Someone deleted it", 404) });
    await openApp("#policies");
    await openSet();
    expect(await screen.findByText("Refused: Someone deleted it")).toBeInTheDocument();
    expect(shown()).toBe("");
  });
});

describe("policies saved nowhere", () => {
  const add = async () => { await openApp("#policies"); await click("Add Tax A"); };

  it.each([
    ["a new scenario", () => scenarios("New scenario"), ""],
    ["the example", () => scenarios("Try the example"), "Carbon tax in force today €44.6, Extra carbon tax, paid back equally €55.4"],
    ["a saved set", () => openSet(), "Saved tax €50"],
  ])("are only replaced by %s after a question", async (_what, replace, next) => {
    await add();
    await replace();
    await userEvent.keyboard("{Escape}");
    await expectShown("Tax A €44.6", "Tax A, €44.6 to €65 per tonne");
    await replace();
    expect(button("Keep them")).toHaveFocus();
    await click("Lose them and continue");
    await waitFor(() => { expect(ratesOf(simulated().policies)).toBe(next); });
  });

  it("raise no question once they are saved, in a set or in a scenario", async () => {
    await add();
    answer({ "POST /api/portfolios": null });
    await click("Save these policies");
    await click("Save");
    await waitFor(() => { expect(screen.queryByRole("dialog")).not.toBeInTheDocument(); });
    await scenarios("New scenario");
    await expectShown("", "");

    await click("Add Tax B");
    expect(scenarioPolicies().getByText("Not saved")).toBeInTheDocument();
    await scenarios("Save");
    expect(scenarioPolicies().getByText('Saved with the scenario "Tax B, €44.6 to €65 per tonne"')).toBeInTheDocument();
    await scenarios("New scenario");
    await expectShown("", "");
    await scenarios(/^Tax B/);
    await expectShown("Tax B €44.6", "Tax B, €44.6 to €65 per tonne");
  });
});

describe("a scenario", () => {
  const LABEL = "Name of this scenario";
  const saveAs = async (name: string) => {
    await click("Scenarios");
    fireEvent.change(screen.getByLabelText(LABEL), { target: { value: name } });
    await click("Save");
  };

  it("saved with the name proposed never gives this name to another rate or another policy", async () => {
    await openApp("#policies");
    await click("Add Tax A");
    fireEvent.change(screen.getByLabelText("The same every year"), { target: { value: "80" } });
    await scenarios("Save");
    expect(say(simulated().portfolio_name)).toBe("Tax A, €80 per tonne");
    fireEvent.change(screen.getByLabelText("The same every year"), { target: { value: "150" } });
    expect(say(simulated().portfolio_name)).toBe("Tax A, €150 per tonne");
    await click("Remove Tax A");
    await click("Add Tax B");
    expect(say(simulated().portfolio_name)).toBe("Tax B, €44.6 to €65 per tonne");
  });

  it("is saved with the choices of step 3, and opened with them", async () => {
    await openApp("#policies");
    await click("Add Tax A");
    await click(/^Step 3/);
    fireEvent.change(screen.getByLabelText("Last year"), { target: { value: "2028" } });
    await userEvent.selectOptions(screen.getByLabelText("Effects compared with"), "No carbon tax");
    await saveAs("Mine");
    await scenarios("New scenario");
    expect(simulated()).toMatchObject({ end_year: 2030, compare_with: "current_law" });
    await scenarios(/^Mine/);
    expect(simulated()).toMatchObject({ portfolio_name: "Mine", end_year: 2028, compare_with: "none" });
  });

  it("is deleted alone, after a question", async () => {
    await openApp("#policies");
    await click("Add Tax A");
    await saveAs("First");
    await saveAs("Second");
    const saved = () => loadSavedScenarios().map(({ name }) => name);
    await scenarios("Delete First");
    expect(button("Keep")).toHaveFocus();
    await click("Keep");
    expect(button("Delete First")).toHaveFocus();
    expect(saved()).toEqual(["Second", "First"]);
    await click("Delete First");
    await click("Delete");
    expect(saved()).toEqual(["Second"]);
    expect(screen.getByRole("dialog")).toHaveFocus();
    await userEvent.keyboard("{Escape}");
    expect(button("Scenarios")).toHaveFocus();
  });

  it("is not said to be saved when the browser has no room left", async () => {
    await openApp("#policies");
    await click("Add Tax A");
    const full = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new Error("full"); });
    await saveAs("Mine");
    expect(await screen.findByText("The scenario was not saved: this browser has no room left")).toBeInTheDocument();
    expect(screen.queryByText(/is saved in this browser$/)).not.toBeInTheDocument();
    expect(scenarioPolicies().getByText("Not saved")).toBeInTheDocument();
    full.mockRestore();
  });
});

describe("a slow answer", () => {
  it("does not bring back a set after another scenario was opened", async () => {
    const set = late(SAVED);
    answer({ "GET /api/portfolios/Saved%20set": set.answer });
    await openApp("#policies");
    await openSet();
    await scenarios("Try the example");
    await set.come();
    expect(say(simulated().portfolio_name)).toMatch(/^Example/);
  });

  it("does not mark as saved what the user changed since", async () => {
    const save = late(null);
    await openApp("#policies");
    await openSet();
    await click("Add Tax A");
    answer({ "PUT /api/portfolios/Saved%20set": save.answer });
    await click("Save these policies");
    await click("Save the changes");
    fireEvent.change(screen.getAllByLabelText("2026")[0], { target: { value: "70" } });
    await save.come();
    await expectShown("Saved tax €70, Tax A €44.6", "Saved set (modified)");
  });

  it("keeps the window open until the set is saved", async () => {
    const save = late(null);
    await openApp("#policies");
    await openSet();
    answer({ "PUT /api/portfolios/Saved%20set": save.answer });
    await click("Save these policies");
    expect(dialog().getByLabelText("Description, if useful")).toHaveValue("Kept");
    await click("Save the changes");
    await userEvent.keyboard("{Escape}");
    expect(button("Saving…")).toBeDisabled();
    await save.come();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});
