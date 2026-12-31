// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Step 4: runs have a name a person recognises, and their details, downloads and comparison are one click away. */

import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { ResultDetailResponse, ResultListItem } from "@/api/types";
import { effectsOf, sensitivityOf } from "@/components/comparison/__tests__/run-figures";
import { mockPolicy, mockRun } from "../mock-library";
import { answer, button, click, openApp, refused, sent, sentTo } from "../open-app";

const FIGURES = {
  effects: { central: [-100.5, 200] as [number, number], survey: [-90, 180] as [number, number] },
  revenue: { central: 5e9, survey: 4.5e9 },
};
const DETAIL: ResultDetailResponse = {
  ...mockRun(),
  manifest_id: "record-1",
  adapter_version: "44.2.2",
  started_at: "2026-03-08T00:00:00Z",
  finished_at: "2026-03-08T00:00:10Z",
  investment_decisions: true,
  columns: ["income", "carbon_tax"],
  column_count: 2,
};

/** Open the results with these runs on the server. */
async function openResults(runs: Partial<ResultListItem>[], address = "#results") {
  answer({ "GET /api/results": runs.map(mockRun) });
  return openApp(address);
}
const list = () => within(screen.getByRole("region", { name: "All runs" }));
const openDetails = async () => {
  const summary = await screen.findByText("Downloads and details of this run");
  const details = summary.closest("details")!;
  details.open = true;
  fireEvent(details, new Event("toggle"));
  return within(details);
};

/** What the server still says of a run that this version cannot read. */
const UNREADABLE: Partial<ResultListItem> = {
  problem: { en: "Made with an earlier version: run it again", fr: "Faite avec une version antérieure : relancez-la" },
  status: "unreadable", data_available: false, policies: [], policy_names: [], start_year: null, end_year: null,
  population_id: null, population_name: null, investment_decisions: null, compare_with: null,
};

beforeEach(() => {
  answer({
    "POST /api/indicators/effects": effectsOf(FIGURES),
    "POST /api/indicators/sensitivity": sensitivityOf(FIGURES),
    "GET /api/results/run-1": DETAIL,
  });
});

describe("the list of runs", () => {
  it("names each run, and says what it computed, on whom and when, never its identifier", async () => {
    await openResults([
      { run_id: "one" },
      { run_id: "two", portfolio_name: null, population_id: "uploaded-1", population_name: "deleted.csv", start_year: 2026, end_year: 2026 },
      { run_id: "three", portfolio_name: null, policies: [], status: "failed" },
      { run_id: "four", data_available: false },
      { ...UNREADABLE, run_id: "five" },
      { ...UNREADABLE, run_id: "six", policies: [mockPolicy("Carbon tax", 80)] },
    ]);
    await waitFor(() => { expect(list().getAllByRole("listitem")).toHaveLength(6); });
    const lines = list().getAllByRole("listitem").map((item) => item.textContent);
    expect(lines[0]).toMatch(/^My taxCarbon tax, €80 per tonneA hundred made-up households · 2026–2030 · Mar 0\d, 2026/);
    expect(lines[1]).toMatch(/^Carbon tax, €80 per tonnedeleted\.csv · 2026 · /);
    expect(lines[2]).toMatch(/^Run without a name.* · did not finish$/);
    expect(lines[3]).toMatch(/ · results no longer on the server$/);
    expect(lines[4]).toMatch(/^My taxMar 0\d, 2026, .* · Made with an earlier version: run it again$/);
    // What tells it apart from another one of the same name
    expect(lines[5]).toMatch(/^My taxCarbon tax, €80 per tonneMar 0\d, 2026, .* · Made with an earlier version: run it again$/);
  });

  it("stays when the figures of a run cannot be shown", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    answer({ "POST /api/indicators/effects": { data: {}, metadata: {} } });
    await openResults([{ run_id: "one" }, { run_id: "two", portfolio_name: "Other tax" }], "#results/one");
    expect(await screen.findByText(/^This part of the page could not be shown/)).toBeInTheDocument();
    expect(list().getAllByRole("listitem")).toHaveLength(2);

    answer({ "POST /api/indicators/effects": effectsOf(FIGURES) });
    await click(/^Other tax/);
    expect(await screen.findByText(/^On average in 2026, /)).toBeInTheDocument();
    expect(screen.queryByText(/could not be shown/)).not.toBeInTheDocument();
  });

  it("keeps what the reader looks at from one run to the next", async () => {
    await openResults([{ run_id: "one" }, { run_id: "two", portfolio_name: "Other tax" }], "#results/one");
    await userEvent.selectOptions(await screen.findByLabelText("Look at"), "Winners and losers");
    await click(/^Other tax/);
    expect(await screen.findByLabelText("Look at")).toHaveValue("winners");
  });

  it("opens a run at its own address and at its top, and deletes one", async () => {
    await openResults([{ run_id: "one" }, { run_id: "two", portfolio_name: "Other tax" }]);
    expect(screen.getByRole("status")).toHaveTextContent("This scenario has not been run yet");
    const scrolled = screen.getByRole("main").firstElementChild!;
    scrolled.scrollTop = 1400;
    await click(/^Other tax/);
    expect(window.location.hash).toBe("#results/two");
    expect(scrolled.scrollTop).toBe(0);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Other tax");
    expect(await screen.findByText(/^On average in 2026, /)).toBeInTheDocument();

    answer({ "DELETE /api/results/two": () => { answer({ "GET /api/results": [mockRun({ run_id: "one" })] }); } });
    await click(/^Delete Other tax/);
    await click("Delete");
    await waitFor(() => { expect(screen.queryByText("Other tax")).not.toBeInTheDocument(); });
    expect(screen.getByRole("region", { name: "All runs" })).toHaveFocus();
    expect(window.location.hash).toBe("#results");
  });

  it("only compares runs with results", async () => {
    await openResults([{ run_id: "one" }, { run_id: "two", data_available: false }, { run_id: "three", status: "failed" }]);
    await waitFor(() => { expect(list().getAllByRole("checkbox")).toHaveLength(3); });
    expect(list().getAllByRole("checkbox").map((box) => (box as HTMLInputElement).disabled)).toEqual([false, true, true]);
  });
});

describe("a run", () => {
  it("says its own rates and fuels under its name, whatever this name says", async () => {
    await openResults([{ portfolio_name: "Tax at 80", policies: [mockPolicy("Carbon tax", 150, ["transport_fuel"])] }], "#results/run-1");
    expect(screen.getByRole("heading", { level: 1 }).parentElement).toHaveTextContent("Tax at 80Carbon tax, €150 per tonne on motor fuels");
    expect(await screen.findByText(/The policies only tax motor fuels: there is no longer any tax on heating oil and natural gas/)).toBeInTheDocument();
  });

  it("says to run it again when an earlier version made it, asks nothing of the server, and can be deleted", async () => {
    await openResults([{ run_id: "good" }, UNREADABLE], "#results/run-1");
    expect(await screen.findByText("Made with an earlier version: run it again.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("My tax");
    expect(sentTo("POST /api/indicators/effects")).toEqual([]);
    expect(screen.queryByText("Downloads and details of this run")).not.toBeInTheDocument();
    expect(list().getAllByRole("checkbox").map((box) => (box as HTMLInputElement).disabled)).toEqual([false, true]);

    answer({ "DELETE /api/results/run-1": () => { answer({ "GET /api/results": [mockRun({ run_id: "good" })] }); } });
    await userEvent.click(screen.getAllByRole("button", { name: /^Delete My tax/ })[1]);
    await click("Delete");
    await waitFor(() => { expect(list().getAllByRole("listitem")).toHaveLength(1); });
  });

  it("shows no figure when it did not finish or when they are gone", async () => {
    const first = await openResults([{ run_id: "one", status: "failed" }], "#results/one");
    expect(await screen.findByText(/did not finish, so it has no results/)).toBeInTheDocument();
    first.unmount();
    await openResults([{ run_id: "one", data_available: false }], "#results/one");
    expect(await screen.findByText(/no longer on the server\. Run it again/)).toBeInTheDocument();
    expect(screen.queryByText(/^On average in 2026, /)).not.toBeInTheDocument();
  });

  it("gives its identifiers, its rows and its investment decisions in its details only", async () => {
    await openResults([{}], "#results/run-1");
    const details = await openDetails();
    expect(await details.findByText("1,000, one per row of the population and year")).toBeInTheDocument();
    const value = (label: string) => details.getByText(label).nextElementSibling;
    expect(value("Cars and heating systems bought")).toHaveTextContent("Simulated");
    expect(value("Identifier of its record")).toHaveTextContent("record-1");
    expect(value("Columns")).toHaveTextContent("income, carbon_tax");
    expect(screen.getAllByText("run-1")).toHaveLength(1);
  });

  it.each([
    ["CSV", "csv"], ["Parquet", "parquet"], ["Replication package", "replication"],
  ])("can be downloaded as %s", async (name, format) => {
    const save = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
    vi.stubGlobal("URL", { ...URL, createObjectURL: () => "blob:x", revokeObjectURL: vi.fn() });
    answer({ [`GET /api/results/run-1/export/${format}`]: () => new Response("data") });
    await openResults([{}], "#results/run-1");
    await openDetails();
    await click(name);
    await waitFor(() => { expect(save).toHaveBeenCalledOnce(); });
    save.mockRestore();
  });

  it("says why it cannot be downloaded", async () => {
    answer({ "GET /api/results/run-1/export/replication": refused("Its record was deleted", 410) });
    await openResults([{}], "#results/run-1");
    await openDetails();
    await click("Replication package");
    expect(await screen.findByText("Refused: Its record was deleted")).toBeInTheDocument();
  });

  it("has no download when it only kept groups, and says why", async () => {
    await openResults([{ keep: "groups" }], "#results/run-1");
    await openDetails();
    expect(button("CSV")).toBeDisabled();
    expect(screen.getByText(/run it again and keep every household/)).toBeInTheDocument();
  });
});

it("compares the runs ticked, the first one as the reference, and exports the figures", async () => {
  const written: string[] = [];
  vi.stubGlobal("Blob", class { constructor(parts: string[]) { written.push(parts.join("")); } });
  vi.stubGlobal("URL", { ...URL, createObjectURL: () => "blob:x", revokeObjectURL: vi.fn() });
  const save = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
  await openResults([
    { run_id: "run-b", portfolio_name: "Tax, higher" },
    { run_id: "run-a", timestamp: "2026-03-07T12:00:00Z" },
    { run_id: "run-c", timestamp: "2026-03-06T12:00:00Z" },
    { run_id: "run-d", policies: [mockPolicy("Carbon tax", 150)] },
  ]);
  const boxes = await screen.findAllByRole("checkbox", { name: /^Compare/ });
  await userEvent.click(boxes[1]);
  await userEvent.click(boxes[0]);
  expect(await screen.findByText("Tax, higher minus My tax")).toBeInTheDocument();
  expect(screen.getAllByText("Tax, higher", { selector: "th" })[0]).toHaveTextContent("Tax, higherCarbon tax, €80 per tonne");
  // Runs of the same name are told apart by what they computed, or else by when they were made
  await userEvent.click(boxes[2]);
  expect(await screen.findByText(/^My tax \(Mar 06, 2026.*\) minus My tax \(Mar 07, 2026.*\)$/)).toBeInTheDocument();
  await userEvent.click(boxes[2]);
  await userEvent.click(boxes[3]);
  expect(await screen.findByText("My tax: Carbon tax, €150 per tonne minus My tax: Carbon tax, €80 per tonne")).toBeInTheDocument();
  await userEvent.click(boxes[3]);

  await click("Export CSV");
  const lines = written[0].split("\n");
  // The mark at the start tells Excel to read the euro sign as UTF-8
  expect(lines[0]).toBe("\ufeffrun,policies,run_id,compared_with,year,line,value,low,high");
  expect(lines[1]).toBe('My tax,"Carbon tax, €80 per tonne",run-a,today\'s law (€44.6 per tonne),2026,"Tax paid by households, before VAT",5000000000,4500000000,5000000000');
  // A loss stays a number that a spreadsheet can add up
  expect(lines[4]).toBe('My tax,"Carbon tax, €80 per tonne",run-a,today\'s law (€44.6 per tonne),2026,Tenth 1 (lowest incomes),-100.5,-100.5,-90');
  expect(lines[14]).toMatch(/^"Tax, higher","Carbon tax, €80 per tonne",run-b,/);
  expect(lines).toHaveLength(1 + 2 * 13);
  expect(sent.map((one) => one.request)).not.toContain("POST /api/runs");
  save.mockRestore();
});
