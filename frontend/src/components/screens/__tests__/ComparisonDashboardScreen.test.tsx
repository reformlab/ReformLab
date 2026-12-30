// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Tests for ComparisonDashboardScreen: the right runs, the right differences, the right ranges. */

import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

vi.mock("@/api/indicators", () => ({ getEffects: vi.fn(), getSensitivity: vi.fn() }));

import { getEffects, getSensitivity } from "@/api/indicators";
import type { ResultListItem } from "@/api/types";
import { effectsOf, sensitivityOf } from "@/components/comparison/__tests__/run-figures";
import { ComparisonDashboardScreen } from "@/components/screens/ComparisonDashboardScreen";

type Figures = Parameters<typeof effectsOf>[0];

// Run B doubles run A. Both fall by a tenth with the survey inputs.
const FIGURES: Record<string, Figures> = {
  "run-a": { effects: { central: [-100, -200], survey: [-90, -180] }, revenue: { central: 5e9, survey: 4.5e9 } },
  "run-b": { effects: { central: [-200, -400], survey: [-180, -360] }, revenue: { central: 10e9, survey: 9e9 } },
};

function makeRun(runId: string, overrides: Partial<ResultListItem> = {}): ResultListItem {
  return {
    run_id: runId,
    timestamp: "2026-03-07T22:00:00+00:00",
    run_kind: "portfolio",
    start_year: 2026,
    end_year: 2026,
    row_count: 10,
    status: "completed",
    data_available: true,
    keep: "households",
    template_name: null,
    policy_type: null,
    portfolio_name: `Policy ${runId.slice(-1).toUpperCase()}`,
    ...overrides,
  };
}

function setup(results = [makeRun("run-a"), makeRun("run-b")], figures = FIGURES) {
  vi.mocked(getEffects).mockImplementation((id) => Promise.resolve(effectsOf(figures[id])));
  vi.mocked(getSensitivity).mockImplementation((id) => Promise.resolve(sensitivityOf(figures[id])));
  const onBack = vi.fn();
  const screenFor = (scenario: string) => (
    <ComparisonDashboardScreen results={results} onBack={onBack} activeScenarioId={scenario} />
  );
  const view = render(screenFor("scenario-1"));
  return { onBack, switchScenario: () => { view.rerender(screenFor("scenario-2")); } };
}

const compareButton = () => screen.getByRole("button", { name: /^compare \d/i });

async function compare(...runIds: string[]) {
  for (const id of runIds) await userEvent.click(screen.getByRole("checkbox", { name: `Select run ${id}` }));
  await userEvent.click(compareButton());
}

/** Cells of one line of the table: each run, then each difference from the first. */
async function line(name: string): Promise<(string | null)[]> {
  const row = (await screen.findByText(name, { selector: "td" })).closest("tr")!;
  return within(row).getAllByRole("cell").slice(1).map((cell) => cell.textContent);
}

describe("ComparisonDashboardScreen", () => {
  it("shows each run and its difference from the first one selected, with ranges", async () => {
    setup();
    await compare("run-a", "run-b");
    expect(await line("Tenth 1 (lowest incomes)")).toEqual([
      "-€100from -€100 to -€90",
      "-€200from -€200 to -€180",
      "-€100from -€100 to -€90", // the same input changes in both runs
    ]);
    expect(await line("Tax paid by households, before VAT")).toEqual([
      "€5.0 bnfrom €4.5 bn to €5.0 bn",
      "€10.0 bnfrom €9.0 bn to €10.0 bn",
      "€5.0 bnfrom €4.5 bn to €5.0 bn",
    ]);
    expect(await line("Change in the State budget, before VAT")).toEqual([
      "+€3,000from +€2,700 to +€3,000",
      "+€6,000from +€5,400 to +€6,000",
      "+€3,000from +€2,700 to +€3,000",
    ]);
    expect(screen.getByText("Policy B minus Policy A")).toBeInTheDocument();
    expect(screen.getByText(/Compared with today's law/)).toBeInTheDocument();
  });

  it("does not compare runs that do not start from the same point", async () => {
    setup(undefined, { ...FIGURES, "run-b": { ...FIGURES["run-b"], comparedWith: "no_carbon_tax" } });
    await compare("run-a", "run-b");
    expect(
      await screen.findByText(
        /cannot be compared: Policy A is compared with today's law \(€44.6 per tonne\), Policy B is compared with no carbon tax/,
      ),
    ).toBeInTheDocument();
    expect(screen.queryByText("Policy B minus Policy A")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Export CSV" })).not.toBeInTheDocument();
  });

  it("gives no State budget for a file without weights", async () => {
    setup(undefined, { ...FIGURES, "run-b": { ...FIGURES["run-b"], weighted: false } });
    await compare("run-a", "run-b");
    expect(await screen.findByText("Policy B minus Policy A")).toBeInTheDocument();
    expect(screen.queryByText(/State budget/)).not.toBeInTheDocument();
  });

  it("exports the figures with what they are compared with", async () => {
    const written: string[] = [];
    vi.stubGlobal("Blob", class { constructor(parts: string[]) { written.push(parts.join("")); } });
    vi.stubGlobal("URL", { createObjectURL: () => "blob:x", revokeObjectURL: vi.fn() });
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    try {
      setup();
      await compare("run-a", "run-b");
      await userEvent.click(await screen.findByRole("button", { name: "Export CSV" }));
      const [header, first] = written[0].split("\n");
      // The mark at the start tells Excel to read the euro sign as UTF-8
      expect(header).toBe("\ufeffrun,run_id,compared_with,year,line,value,low,high");
      expect(first).toMatch(/^Policy A,run-a,today's law \(€44\.6 per tonne\),2026,/);
    } finally {
      click.mockRestore();
      vi.unstubAllGlobals();
    }
  });

  it("takes the first run selected as the reference", async () => {
    setup();
    await compare("run-b", "run-a");
    expect(await screen.findByText("Policy A minus Policy B")).toBeInTheDocument();
    expect((await line("Tenth 1 (lowest incomes)"))[2]).toBe("+€100from +€90 to +€100");
  });

  it("tells two runs of the same policy apart", async () => {
    setup([makeRun("run-a", { portfolio_name: "Tax" }), makeRun("run-b", { portfolio_name: "Tax" })]);
    await compare("run-a", "run-b");
    expect(await screen.findByText("Tax (run-b) minus Tax (run-a)")).toBeInTheDocument();
  });

  it("warns when the populations differ, and gives no range for the difference", async () => {
    setup(undefined, { ...FIGURES, "run-b": { ...FIGURES["run-b"], population: "other" } });
    await compare("run-a", "run-b");
    expect(await screen.findByText(/different populations/)).toBeInTheDocument();
    expect((await line("Tenth 1 (lowest incomes)"))[2]).toBe("-€100");
  });

  it("says when households buy cars and heating in one run only", async () => {
    setup(undefined, { ...FIGURES, "run-b": { ...FIGURES["run-b"], purchases: true } });
    await compare("run-a", "run-b");
    expect(await screen.findByText(/buy cars and heating systems in Policy B only/)).toBeInTheDocument();
  });

  it("says when the runs do not sort households in the same way", async () => {
    setup(undefined, { ...FIGURES, "run-b": { ...FIGURES["run-b"], tenthsBy: "standard_of_living" } });
    await compare("run-a", "run-b");
    expect(await screen.findByText(/do not sort households in the same way/)).toBeInTheDocument();
  });

  it("still compares runs without a range, and says so", async () => {
    setup();
    vi.mocked(getSensitivity).mockRejectedValue(new Error("no variants"));
    await compare("run-a", "run-b");
    expect(await line("Tenth 1 (lowest incomes)")).toEqual(["-€100", "-€200", "-€100"]);
    expect(screen.getByText(/No range for Policy A: no variants\./)).toBeInTheDocument();
  });

  it("names the run that has no effect to show", async () => {
    setup();
    vi.mocked(getEffects).mockRejectedValue(new Error("no household income"));
    await compare("run-a", "run-b");
    expect(await screen.findByText(/Policy A: no household income/)).toBeInTheDocument();
  });

  it("only compares years that every run has", async () => {
    setup(undefined, { ...FIGURES, "run-a": { ...FIGURES["run-a"], years: [2026, 2027] }, "run-b": { ...FIGURES["run-b"], years: [2027, 2028] } });
    await compare("run-a", "run-b");
    const years = within(await screen.findByLabelText("Year compared")).getAllByRole("option");
    expect(years.map((option) => option.textContent)).toEqual(["2027"]);
  });

  it("says when the runs have no year in common", async () => {
    setup(undefined, { ...FIGURES, "run-b": { ...FIGURES["run-b"], years: [2030] } });
    await compare("run-a", "run-b");
    expect(await screen.findByText(/no year in common/)).toBeInTheDocument();
  });

  it("needs two completed runs with data", async () => {
    setup([
      makeRun("run-a"),
      makeRun("run-b", { data_available: false }),
      makeRun("run-c", { status: "failed", data_available: false }),
    ]);
    await userEvent.click(screen.getByRole("checkbox", { name: "Select run run-a" }));
    expect(compareButton()).toBeDisabled();
    expect(screen.getByRole("checkbox", { name: "Select run run-b" })).toBeDisabled();
    expect(screen.queryByRole("checkbox", { name: "Select run run-c" })).not.toBeInTheDocument();
    expect(screen.getByText("2 runs completed, 1 failed (excluded from comparison)")).toBeInTheDocument();
  });

  it("clears the comparison when the scenario changes", async () => {
    const { switchScenario } = setup();
    await compare("run-a", "run-b");
    expect(await screen.findByText("Policy B minus Policy A")).toBeInTheDocument();
    switchScenario();
    expect(screen.queryByText("Policy B minus Policy A")).not.toBeInTheDocument();
    expect(screen.getByText(/0\/5 selected/)).toBeInTheDocument();
  });

  it("goes back", async () => {
    const { onBack } = setup();
    await userEvent.click(screen.getByRole("button", { name: "Back" }));
    expect(onBack).toHaveBeenCalledOnce();
  });
});
