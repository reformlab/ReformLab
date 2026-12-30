// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Step 1 always shows the policies that a run would simulate, and they are never lost without a question. */

import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import type { PortfolioDetailResponse } from "@/api/types";
import { mockTemplate } from "../mock-library";
import { answer, button, click, late, openApp, ratesOf, refused, sentTo, simulated } from "../open-app";

const SAVED: PortfolioDetailResponse = {
  name: "Saved set",
  description: "Kept",
  policy_count: 1,
  policies: [{ name: "Saved tax", policy_type: "carbon_tax", rate_schedule: { 2026: 50, 2027: 50 }, parameters: {} }],
};

const scenarioPolicies = () => within(screen.getByRole("region", { name: "Policies of this scenario" }));
/** What step 1 shows, written as `ratesOf` does. */
const shown = () => scenarioPolicies().queryAllByRole("article").map((card) =>
  `${card.getAttribute("aria-label")} €${within(card).getByLabelText<HTMLInputElement>("2026").value}`).join(", ");
const expectShown = async (policies: string, name: string) => {
  await waitFor(() => { expect(shown()).toBe(policies); });
  expect(ratesOf(simulated().policies)).toBe(policies);
  expect(simulated().portfolio_name).toBe(name);
};
const openSet = async (name = /^Saved set/) => { await click("Open saved policies"); await click(name); };
const scenarios = async (action: string | RegExp) => { await click("Scenarios"); await click(action); };
const dialog = () => within(screen.getByRole("dialog"));

beforeEach(() => {
  answer({
    "GET /api/templates": { templates: [mockTemplate("Tax A"), mockTemplate("Tax B"), mockTemplate("Aid", {
      type: "vehicle_malus", runtime_availability: "live_unavailable", availability_reason: "Only carbon taxes are computed",
    })] },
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

  it("only offer what is computed, and say why the rest is not", async () => {
    await openApp("#policies");
    await screen.findByRole("button", { name: "Add Tax A" });
    expect(screen.queryByRole("button", { name: "Add Aid" })).not.toBeInTheDocument();
    expect(screen.getByText("Not in this list: vehicle malus. Only carbon taxes are computed.")).toBeInTheDocument();
  });

  it("say when they add up, and only ask for it when there are several", async () => {
    answer({ "POST /api/portfolios/validate": { overlaps: [{ policy_indices: [0, 1], description: "Both tax gas." }] } });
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
  });

  it("stay when the set they come from is deleted, and are then saved nowhere", async () => {
    await openApp("#policies");
    await openSet();
    await click("Open saved policies");
    await click("Delete Saved set");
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
    await scenarios("Save");
    await scenarios("New scenario");
    await expectShown("", "");
    await scenarios(/^Tax B/);
    await expectShown("Tax B €44.6", "Tax B, €44.6 to €65 per tonne");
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
    expect(simulated().portfolio_name).toMatch(/^Example/);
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
