// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The way of a newcomer: from the password to "who pays?", by the example or with one's own policy. */

import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import App from "@/App";
import { effectsOf } from "@/components/comparison/__tests__/run-figures";
import { AppProvider } from "@/contexts/AppContext";
import { t } from "@/language";
import exampleRun from "./fixtures/example-run.json";
import serverAnswers from "./fixtures/server-answers.json";
import { mockPopulation, mockRun, mockTemplate, text } from "./mock-library";
import { answer, button, click, late, openApp, refused, sent, sentTo } from "./open-app";

const RUN = mockRun({ portfolio_name: exampleRun.portfolio_name, population_id: "fr-types-2019" });
const steps = () => within(screen.getByRole("navigation", { name: "Steps" }));
const go = (address: string) => act(async () => {
  window.location.hash = address;
  window.dispatchEvent(new HashChangeEvent("hashchange"));
});

beforeEach(() => {
  answer({
    "POST /api/auth/login": { token: "token" },
    "GET /api/populations": { populations: [mockPopulation({ id: "fr-types-2019", name: "French households" })] },
    "GET /api/templates": { templates: [mockTemplate("Carbon tax")] },
    "POST /api/runs": () => { answer({ "GET /api/results": [RUN] }); return { run_id: RUN.run_id }; },
    "POST /api/indicators/effects": effectsOf({
      effects: { central: [73, -30], survey: [92, -86] }, revenue: { central: 10e9, survey: 11e9 },
    }),
  });
});

it("a newcomer logs in, reads what the tool does, runs the example and reads who pays", async () => {
  render(<AppProvider><App /></AppProvider>);
  await userEvent.type(screen.getByLabelText("Password"), "secret");
  await click(/enter/i);
  expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent(/what a carbon tax, an energy voucher, an aid to buy something or a reform of the income tax changes in France/);

  await click("Try the example");
  expect(screen.getByRole("note")).toHaveTextContent(t.example.note);
  await click("Run the simulation");

  // tests/acceptance/test_screen_requests.py sends the same file to the real server
  expect(sentTo("POST /api/runs")).toEqual([exampleRun]);
  expect(await screen.findByText(/tenth 10 loses income and tenth 1 gains some/)).toBeInTheDocument();
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(t.example.name);
  expect(screen.getByRole("note")).toHaveTextContent(t.example.note);
  expect(steps().getAllByRole("button", { name: /, done$/ })).toHaveLength(4);
});

it("a newcomer chooses a policy, then a population, then runs, and each step is ticked", async () => {
  await openApp();
  await click("Start with my own policy");
  expect(button(/^Next/)).toBeDisabled();
  await click("Add Carbon tax");
  expect(button("Step 1: Policy, done")).toHaveTextContent("Carbon tax, €44.6 to €65 per tonne");
  await click("Next: Population");
  expect(button(/^Next/)).toBeDisabled();
  await click("Choose");
  await click("Next: Run");
  expect(button("Step 3: Run")).toBeInTheDocument();
  await click("Run the simulation");
  expect(await screen.findByText(/^On average in 20\d\d, /)).toBeInTheDocument();
  expect(sentTo("POST /api/runs")).toEqual([
    expect.objectContaining({
      portfolio_name: { en: "Carbon tax, €44.6 to €65 per tonne", fr: "Carbon tax [fr], de 44,6 € à 65 € par tonne" },
      population_id: "fr-types-2019",
    }),
  ]);
});

describe("step 3", () => {
  const openRun = async () => { await openApp(); await click("Try the example"); };

  it("has the only button that runs", async () => {
    await openRun();
    for (const [address, buttons] of [["#policies", 0], ["#population", 0], ["#run", 1], ["#results", 0]] as const) {
      await go(address);
      expect(screen.queryAllByRole("button", { name: /^Run the simulation/ })).toHaveLength(buttons);
    }
  });

  it("says which tax has no value for which years", async () => {
    await openRun();
    await userEvent.clear(screen.getByLabelText("Last year"));
    await userEvent.type(screen.getByLabelText("Last year"), "2032");
    expect(screen.getByRole("alert")).toHaveTextContent('"Carbon tax in force today" has no value for 2031 and 2032: give one in step 1.');
    expect(screen.getByRole("alert")).toHaveTextContent('"Extra carbon tax, paid back equally" has no value for 2031 and 2032');
    expect(button("Run the simulation")).toBeDisabled();
  });

  it("keeps the results of some years only, and says that households decide every year", async () => {
    await openRun();
    const every = () => screen.queryByLabelText("Keep the results");
    await userEvent.selectOptions(every()!, "every 5 years");
    for (const [last, kept] of [["2036", "2026, 2031 and 2036"], ["2035", "2026, 2031 and 2035"]]) {
      fireEvent.change(screen.getByLabelText("Last year"), { target: { value: last } });
      expect(screen.getByText(`Households decide every year; the results are kept for ${kept}.`)).toBeInTheDocument();
    }
    // Both ends are always kept
    fireEvent.change(screen.getByLabelText("Last year"), { target: { value: "2027" } });
    expect(every()).not.toBeInTheDocument();
    expect(screen.queryByText(/Households decide every year/)).not.toBeInTheDocument();
  });

  it("sends every choice it offers", async () => {
    answer({
      "GET /api/decisions": serverAnswers["GET /api/decisions"],
      "GET /api/runs/group-columns?population_id=fr-types-2019": { rows: 100, columns: [{ name: "dwelling", meaning: text("House or flat"), values: ["flat", "house"], labels: {} }] },
    });
    await openRun();
    for (const [label, year] of [["First year", "2027"], ["Last year", "2029"]]) {
      fireEvent.change(screen.getByLabelText(label), { target: { value: year } });
    }
    await userEvent.selectOptions(screen.getByLabelText("Keep the results"), "every 2 years");
    await userEvent.selectOptions(screen.getByLabelText("Effects compared with"), "No carbon tax");
    await userEvent.click(await screen.findByRole("checkbox", { name: "Solar panels" }));
    await userEvent.click(screen.getByLabelText("Keep groups only"));
    await userEvent.click(await screen.findByLabelText("House or flat"));
    await click("Run the simulation");
    expect(sentTo("POST /api/runs")).toEqual([{
      ...exampleRun,
      portfolio_name: { en: expect.stringMatching(/^Carbon tax in force today/), fr: expect.stringMatching(/^Taxe carbone en vigueur/) },
      start_year: 2027, end_year: 2029, step_years: 2, compare_with: "none", decisions: ["solar_panels"], keep: "groups", group_by: ["dwelling"],
    }]);
  });

  it("shows why the server refuses, then nothing once something is changed", async () => {
    answer({ "POST /api/runs": refused("The disk is full", 500) });
    await openRun();
    await click("Run the simulation");
    expect(await screen.findByRole("alert")).toHaveTextContent("The disk is full");
    await userEvent.selectOptions(screen.getByLabelText("Effects compared with"), "No carbon tax");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("does not run what needs more memory than the server has", async () => {
    const message = text("It needs 12 GB, and 8 are free");
    const told = { should_warn: true, what: text("Too large"), message, fix: text("Fewer years") };
    answer({ "POST /api/runs/memory-check": told });
    await openRun();
    await click("Run the simulation");
    expect(await screen.findByRole("alert")).toHaveTextContent(/Too large.*It needs 12 GB, and 8 are free.*Fewer years/);
    expect(sentTo("POST /api/runs")).toEqual([]);
  });

  it("does not take away someone who went to another step during the run", async () => {
    const run = late({ run_id: "run-1" });
    answer({ "POST /api/runs": run.answer });
    await openRun();
    await click("Run the simulation");
    await go("#policies");
    await run.come();
    expect(window.location.hash).toBe("#policies");
    await waitFor(() => { expect(button("Step 4: Results, done")).toBeInTheDocument(); });
  });
});

describe("the page opened again", () => {
  it("is at the same step, with the same scenario", async () => {
    const first = await openApp();
    await click("Try the example");
    first.unmount();
    await openApp();
    await waitFor(() => { expect(window.location.hash).toBe("#run"); });
    expect(button("Scenarios")).toHaveTextContent(t.example.name);
  });

  it.each(["#policies", "#population", "#run", "#results"])("follows a link to %s, even at the first visit", async (address) => {
    await openApp(address);
    expect(steps().getByRole("button", { current: "step" })).toBeInTheDocument();
    expect(window.location.hash).toBe(address);
  });

  it("is the first page when the link or what the browser kept cannot be read", async () => {
    localStorage.setItem("reformlab-scenario", "invalid{");
    await openApp("#not-a-step");
    expect(button("Start with my own policy")).toBeInTheDocument();
  });
});

it("asks for the password again when the session has expired", async () => {
  answer({
    "GET /api/portfolios": [{ name: "Mine", description: "", policy_count: 1 }],
    "GET /api/portfolios/Mine": () => Response.json(null, { status: 401 }),
  });
  await openApp("#policies");
  await click("Open saved policies");
  await click(/^Mine/);
  expect(await screen.findByLabelText("Password")).toBeInTheDocument();
});

it("says when the server does not answer", async () => {
  answer({ "GET /api/health": () => Response.json(null, { status: 502 }) });
  await openApp();
  expect(await screen.findByRole("alert")).toHaveTextContent("The server does not answer");
  expect(sent).toEqual([]);
});

it("shows the steps in a row, without side panels, on a phone", async () => {
  window.innerWidth = 375;
  await openApp("#policies");
  expect(steps().getAllByRole("button")).toHaveLength(4);
  expect(screen.queryByRole("button", { name: /panel/ })).not.toBeInTheDocument();
});
