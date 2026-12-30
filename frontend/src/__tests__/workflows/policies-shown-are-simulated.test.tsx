// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Step 1 always shows the policies that a run would simulate, with the real state of the application. */

import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { useState } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/portfolios", () => ({
  listPortfolios: vi.fn(),
  getPortfolio: vi.fn(),
  createPortfolio: vi.fn(() => Promise.resolve("v1")),
  updatePortfolio: vi.fn(),
  deletePortfolio: vi.fn(() => Promise.resolve()),
  clonePortfolio: vi.fn(),
  validatePortfolio: vi.fn(() => Promise.resolve({ overlaps: [] })),
}));
vi.mock("@/api/populations", () => ({ listPopulations: vi.fn(() => Promise.resolve([])), getPopulationProfile: vi.fn() }));
vi.mock("@/api/templates", () => ({ listTemplates: vi.fn(), getTemplate: vi.fn(), createBlankPolicy: vi.fn() }));
vi.mock("@/api/categories", () => ({ listCategories: vi.fn(() => Promise.resolve([])) }));
vi.mock("@/api/results", () => ({ listResults: vi.fn(() => Promise.resolve([])) }));
vi.mock("@/api/data-fusion", () => ({
  listDataSources: vi.fn(() => Promise.resolve({})),
  listMergeMethods: vi.fn(() => Promise.resolve([])),
}));

import { setAuthToken } from "@/api/client";
import { deletePortfolio, getPortfolio, listPortfolios, updatePortfolio } from "@/api/portfolios";
import { getTemplate, listTemplates } from "@/api/templates";
import type { PortfolioDetailResponse, TemplateDetailResponse } from "@/api/types";
import { PoliciesStageScreen } from "@/components/screens/PoliciesStageScreen";
import { AppProvider, useAppState } from "@/contexts/AppContext";
import { DEMO_TEMPLATE_ID } from "@/data/demo-scenario";
import { scenarioPolicy } from "@/utils/scenarioPolicy";

const template = (id: string, name: string): TemplateDetailResponse => ({
  id,
  name,
  type: "carbon_tax",
  parameter_count: 0,
  description: "",
  parameter_groups: [],
  is_custom: false,
  runtime_availability: "live_ready",
  availability_reason: null,
  default_policy: { rate_schedule: { "2026": 100 } },
});
const TEMPLATES = [template(DEMO_TEMPLATE_ID, "Tax of the demo"), template("other-tax", "Other tax")];
const SAVED: PortfolioDetailResponse = {
  name: "saved-set",
  description: "Kept",
  version_id: "v1",
  policies: [{ name: "Saved tax", policy_type: "carbon_tax", rate_schedule: { "2026": 50 }, parameters: {} }],
  policy_count: 1,
};

/** The actions of the top bar, and the policies that a run would simulate. */
function Workspace() {
  const state = useAppState();
  const [open, setOpen] = useState(true);
  const { name, unsaved } = scenarioPolicy(state.activeScenario);
  const simulated = unsaved?.map((entry) => entry.name).join(", ");
  const rates = unsaved?.map((entry) => JSON.stringify(entry.rateSchedule)).join(", ");
  return (
    <>
      <p data-testid="simulated">{`${name ?? "nothing"}${simulated ? `: ${simulated}` : ""}`}</p>
      <p data-testid="rates">{rates}</p>
      <button onClick={() => state.createNewScenario()}>New scenario</button>
      <button onClick={state.saveCurrentScenario}>Save scenario</button>
      <button onClick={state.cloneCurrentScenario}>Clone scenario</button>
      <button onClick={() => state.loadSavedScenario(state.savedScenarios[0].id)}>Open saved scenario</button>
      <button onClick={() => { setOpen(!open); }}>Leave or open step 1</button>
      {open && <PoliciesStageScreen />}
    </>
  );
}

const start = () => render(<AppProvider><Workspace /></AppProvider>);
const click = (name: string) => act(async () => { fireEvent.click(screen.getByRole("button", { name })); });
const add = async (name: string) => {
  const card = await within(screen.getByRole("region", { name: "Policy template browser" })).findByText(name);
  await act(async () => { fireEvent.click(card); });
};
const load = async (name = /saved-set/) => {
  await click("Load");
  await act(async () => { fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name })); });
};
const rate = (year: number) => screen.getByLabelText<HTMLInputElement>(`Value for year ${year}`);
const type = (year: number, value: string) => act(async () => { fireEvent.change(rate(year), { target: { value } }); });
const simulatedRates = () => screen.getByTestId("rates").textContent;
const simulated = () => screen.getByTestId("simulated").textContent;
const shown = () => {
  const list = screen.queryByRole("region", { name: "Policy Set Composition" });
  return ["Tax of the demo", "Other tax", "Saved tax"].flatMap((name) =>
    list ? within(list).queryAllByText(name).map(() => name) : []);
};

describe("policies shown in step 1 and policies simulated", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    setAuthToken("token");
    vi.mocked(listTemplates).mockResolvedValue(TEMPLATES);
    vi.mocked(getTemplate).mockImplementation((id) => Promise.resolve(TEMPLATES.find((t) => t.id === id)!));
    vi.mocked(listPortfolios).mockResolvedValue([SAVED]);
    vi.mocked(getPortfolio).mockResolvedValue(SAVED);
  });

  it("are the policy of the demo at the first launch", async () => {
    start();
    await waitFor(() => { expect(shown()).toEqual(["Tax of the demo"]); });
    expect(simulated()).toBe(DEMO_TEMPLATE_ID);

    await add("Other tax");
    expect(shown()).toEqual(["Tax of the demo", "Other tax"]);
    expect(simulated()).toBe("Unsaved policy set: Tax of the demo, Other tax");

    await click("Clear");
    expect([shown(), simulated()]).toEqual([[], "nothing"]);
  });

  it("stay the same when a scenario is cloned", async () => {
    start();
    await click("New scenario");
    await add("Other tax");
    await click("Clone scenario");
    expect(shown()).toEqual(["Other tax"]);
    expect(simulated()).toBe("Unsaved policy set: Other tax");
  });

  it("are empty in a new scenario", async () => {
    start();
    await click("New scenario");
    expect([shown(), simulated()]).toEqual([[], "nothing"]);
    await add("Other tax");
    await click("New scenario");
    expect([shown(), simulated()]).toEqual([[], "nothing"]);
  });

  it("are the ones of the saved scenario when it is opened", async () => {
    start();
    await click("New scenario");
    await load();
    expect([shown(), simulated()]).toEqual([["Saved tax"], "saved-set"]);
    await add("Other tax");
    expect(simulated()).toBe("saved-set (modified): Saved tax, Other tax");
    await click("Save scenario");

    // Goes on with other policies, in the same scenario then in a new one
    await add("Other tax");
    await click("Open saved scenario");
    expect(shown()).toEqual(["Other tax", "Saved tax"]);
    expect(simulated()).toBe("saved-set (modified): Saved tax, Other tax");
    await click("New scenario");
    await click("Open saved scenario");
    expect(shown()).toEqual(["Other tax", "Saved tax"]);
    expect(simulated()).toBe("saved-set (modified): Saved tax, Other tax");
  });

  it("stay the same when the set they come from is deleted", async () => {
    start();
    await click("New scenario");
    await load();
    await click("Load");
    await click("Delete policy set saved-set");
    expect(shown()).toEqual(["Saved tax"]);
    expect(simulated()).toBe("Unsaved policy set: Saved tax");
  });

  it("stay the same when the page is opened again, saved or not", async () => {
    const first = start();
    await click("New scenario");
    await load();
    first.unmount();
    const second = start();
    await waitFor(() => { expect(shown()).toEqual(["Saved tax"]); });
    expect(simulated()).toBe("saved-set");

    await click("Remove policy");
    expect([shown(), simulated()]).toEqual([[], "nothing"]);
    second.unmount();
    start();
    await waitFor(() => { expect(listPortfolios).toHaveBeenCalledTimes(3); });
    expect([shown(), simulated()]).toEqual([[], "nothing"]);
  });

  it("do not change when a saved set arrives after another scenario was opened", async () => {
    let answer: (set: PortfolioDetailResponse) => void = () => undefined;
    vi.mocked(getPortfolio).mockReturnValue(new Promise((resolve) => { answer = resolve; }));
    start();
    await click("New scenario");
    await add("Other tax");
    await click("Save scenario");
    await click("New scenario");
    await load();
    await click("Open saved scenario");
    await act(async () => { answer(SAVED); });
    expect(shown()).toEqual(["Other tax"]);
    expect(simulated()).toBe("Unsaved policy set: Other tax");
  });

  it("are said to be missing when the set of the scenario was deleted elsewhere", async () => {
    const first = start();
    await click("New scenario");
    await load();
    first.unmount();
    vi.mocked(getPortfolio).mockRejectedValue(new Error("404"));
    start();
    expect(await screen.findByRole("alert")).toHaveTextContent("“saved-set” of this scenario cannot be read");
    expect([shown(), simulated()]).toEqual([[], "saved-set"]);
    await add("Other tax");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(simulated()).toBe("saved-set (modified): Other tax");
  });

  it("get a different number each, even after the page is opened again", async () => {
    const first = start();
    await click("New scenario");
    await add("Other tax");
    first.unmount();
    start();
    await waitFor(() => { expect(shown()).toEqual(["Other tax"]); });
    await add("Other tax");
    const { unsavedPolicies } = JSON.parse(localStorage.getItem("reformlab-active-scenario")!);
    expect(new Set(unsavedPolicies.map((entry: { instanceId: string }) => entry.instanceId)).size).toBe(2);
  });

  it("have the rates of the set loaded last, even in a card left open", async () => {
    const other = { ...SAVED, name: "other-set", policies: [{ ...SAVED.policies[0], rate_schedule: { "2026": 10, "2027": 20 } }] };
    vi.mocked(listPortfolios).mockResolvedValue([SAVED, other]);
    vi.mocked(getPortfolio).mockImplementation((name) => Promise.resolve(name === "other-set" ? other : SAVED));
    start();
    await click("New scenario");
    await load();
    await click("Expand parameters");
    expect(rate(2026).value).toBe("50");
    await load(/other-set/);
    expect([rate(2026).value, rate(2027).value]).toEqual(["10", "20"]);
    await type(2026, "44,6");
    expect(simulatedRates()).toBe('{"2026":44.6,"2027":20}');
  });

  it("never keep a rate that the table no longer shows", async () => {
    start();
    await click("New scenario");
    await add("Other tax");
    await click("Expand parameters");
    await click("Add Year");
    await click("Add Year");
    await type(2027, "");
    await type(2028, "900");
    expect(simulatedRates()).toBe('{"2026":100,"2028":900}');
    expect(screen.getByText(/rate for 2027/)).toBeInTheDocument();
    expect(screen.getByLabelText("Policy set has issues")).toBeInTheDocument();
  });

  /** An answer of the server that comes when the test says so. */
  const late = <T,>(value: T) => {
    let come: () => void = () => undefined;
    const answer = new Promise<T>((resolve) => { come = () => { resolve(value); }; });
    return { answer, come: () => act(async () => { come(); }) };
  };
  const confirmSave = () => act(async () => {
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Save" }));
  });

  it.each([
    ["deleted", "Unsaved policy set: Saved tax, Other tax"],
    ["saved", "saved-set (modified): Saved tax, Other tax"],
  ])("keep a policy whose answer comes while the set is being %s", async (action, expected) => {
    const template = late(TEMPLATES[1]);
    const request = late(SAVED);
    vi.mocked(updatePortfolio).mockReturnValue(request.answer);
    vi.mocked(deletePortfolio).mockReturnValue(request.answer.then(() => undefined));
    start();
    await click("New scenario");
    await load();
    vi.mocked(getTemplate).mockReturnValue(template.answer);
    await add("Other tax");
    if (action === "deleted") await click("Delete policy set saved-set");
    else { await click("Save"); await confirmSave(); }
    await add("Tax of the demo"); // Too late: refused, as everything else on screen
    await template.come();
    await request.come();
    expect(shown()).toEqual(["Other tax", "Saved tax"]);
    expect(simulated()).toBe(expected);
  });

  it.each(["Save", "Delete policy set saved-set", "Load"])(
    "are those of the screen when the user left it during a slow answer to %s", async (action) => {
      const request = late(SAVED);
      vi.mocked(updatePortfolio).mockReturnValue(request.answer);
      vi.mocked(deletePortfolio).mockReturnValue(request.answer.then(() => undefined));
      start();
      await click("New scenario");
      await load();
      await add("Other tax");
      if (action === "Load") { vi.mocked(getPortfolio).mockReturnValue(request.answer); await load(); }
      else await click(action);
      if (action === "Save") await confirmSave();
      await click("Leave or open step 1");
      await click("Leave or open step 1");
      await add("Tax of the demo");
      expect(shown()).toEqual(["Tax of the demo", "Other tax", "Saved tax"]);
      await request.come();
      expect(shown()).toEqual(["Tax of the demo", "Other tax", "Saved tax"]);
      expect(simulated()).toMatch(/: Saved tax, Other tax, Tax of the demo$/);
    },
  );

  it("cannot be changed while a set is loaded, saved or deleted", async () => {
    let answer: () => void = () => undefined;
    const wait = <T,>(value: T) => new Promise<T>((resolve) => { answer = () => { resolve(value); }; });
    start();
    await click("New scenario");
    vi.mocked(getPortfolio).mockReturnValue(wait(SAVED));
    await load();
    expect(screen.getByRole("button", { name: "Delete policy set saved-set" })).toBeDisabled();
    await act(async () => { answer(); });
    await click("Expand parameters");
    expect(rate(2026)).toBeEnabled();

    vi.mocked(updatePortfolio).mockReturnValue(wait(SAVED));
    await click("Save");
    const dialog = within(screen.getByRole("dialog"));
    expect(dialog.getByLabelText<HTMLInputElement>("Description").value).toBe("Kept");
    expect(dialog.getByLabelText<HTMLInputElement>(/Policy set name/).value).toBe("saved-set");
    await act(async () => { fireEvent.click(dialog.getByRole("button", { name: "Save" })); });
    expect(rate(2026)).toBeDisabled();
    await act(async () => { fireEvent.keyDown(screen.getByRole("dialog"), { key: "Escape" }); });
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    await act(async () => { answer(); });
    expect(updatePortfolio).toHaveBeenCalledWith("saved-set", expect.objectContaining({ description: "Kept" }));

    vi.mocked(deletePortfolio).mockReturnValue(wait(undefined));
    await click("Delete policy set saved-set");
    expect(rate(2026)).toBeDisabled();
    await act(async () => { answer(); });
    await type(2026, "123");
    expect(simulatedRates()).toBe('{"2026":123}');
  });
});
