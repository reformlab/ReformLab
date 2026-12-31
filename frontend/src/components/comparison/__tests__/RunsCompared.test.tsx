// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Several runs side by side: the right differences, the right ranges. */

import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/indicators", () => ({ getEffects: vi.fn(), getSensitivity: vi.fn() }));
vi.mock("@/utils/save-file", async (original) => ({ ...(await original<object>()), saveCsv: vi.fn() }));

import { ApiError } from "@/api/client";
import { getEffects, getSensitivity } from "@/api/indicators";
import { RunsCompared } from "@/components/comparison/RunsCompared";
import { saveCsv } from "@/utils/save-file";
import { effectsOf, sensitivityOf } from "./run-figures";

type Figures = Parameters<typeof effectsOf>[0];

// Run B doubles run A. Both fall by a tenth with the survey inputs.
const FIGURES: Record<string, Figures> = {
  "run-a": { effects: { central: [-100, -200], survey: [-90, -180] }, revenue: { central: 5e9, survey: 4.5e9 } },
  "run-b": { effects: { central: [-200, -400], survey: [-180, -360] }, revenue: { central: 10e9, survey: 9e9 } },
};

function serve(figures: typeof FIGURES) {
  vi.mocked(getEffects).mockImplementation((id) => Promise.resolve(effectsOf(figures[id])));
  vi.mocked(getSensitivity).mockImplementation((id) => Promise.resolve(sensitivityOf(figures[id])));
}
/** Compare run-a with run-b, unless `ids` says otherwise. */
const compare = (ids = ["run-a", "run-b"]) =>
  render(<RunsCompared runs={ids.map((id) => ({ id, label: `Policy ${id.slice(-1).toUpperCase()}`, computed: "Carbon tax, €80 per tonne", values: ["Carbon tax, €80 per tonne"] }))} />);
/** The same runs, with something else about the second one. */
const withB = (figures: Partial<Figures>) => ({ ...FIGURES, "run-b": { ...FIGURES["run-b"], ...figures } });

/** Cells of one line of the table: each run, then each difference from the first. */
async function line(name: string): Promise<(string | null)[]> {
  const row = (await screen.findByText(name, { selector: "td" })).closest("tr")!;
  return within(row).getAllByRole("cell").slice(1).map((cell) => cell.textContent?.replace(/\s+/g, " "));
}

describe("RunsCompared", () => {
  beforeEach(() => { serve(FIGURES); });

  it("shows each run and its difference from the first one, with ranges", async () => {
    compare();
    expect(await line("Tenth 1 (lowest incomes)")).toEqual([
      "-€100from -€100 to -€90",
      "-€200from -€200 to -€180",
      "-€100from -€100 to -€90", // the same input changes in both runs
    ]);
    expect(await line("Tax paid by households, before VAT")).toEqual([
      "€5.0 bnfrom €4.5 bn to €5.0 bn",
      "€10.0 bnfrom €9.0 bn to €10.0 bn",
      "+€5.0 bnfrom +€4.5 bn to +€5.0 bn",
    ]);
    expect(await line("Change in the State budget, before VAT")).toEqual([
      "+€3,000from +€2,700 to +€3,000",
      "+€6,000from +€5,400 to +€6,000",
      "+€3,000from +€2,700 to +€3,000",
    ]);
    expect(screen.getByText("Policy B minus Policy A")).toBeInTheDocument();
    expect(screen.getByText(/Compared with today's law/)).toBeInTheDocument();
  });

  it("puts what each run costs the State beside its effect on the poorest, before the chart", async () => {
    compare();
    const [brief] = await screen.findAllByRole("table");
    const rows = within(brief).getAllByRole("row").map((row) => [...row.children].map((cell) => cell.textContent?.replace(/\s+/g, " ")));
    expect(rows).toEqual([
      ["2026", "Tenth 1 (lowest incomes)", "Change in the State budget, before VAT"],
      ["Policy A", "-€100from -€100 to -€90", "+€3,000from +€2,700 to +€3,000"],
      ["Policy B", "-€200from -€200 to -€180", "+€6,000from +€5,400 to +€6,000"],
    ]);
  });

  it("saves every year and line of each run in one table", async () => {
    vi.mocked(saveCsv).mockClear();
    compare();
    const save = await screen.findByRole("button", { name: "Export CSV" });
    await waitFor(() => { expect(save).toBeEnabled(); });
    await userEvent.click(save);
    const [lines, name] = vi.mocked(saveCsv).mock.calls[0];
    expect(name).toBe("comparison");
    expect(lines[0]).toEqual({
      run: "Policy A", policies: "Carbon tax, €80 per tonne", run_id: "run-a", compared_with: "today's law (€44.6 per tonne)",
      year: 2026, line: "Tax paid by households, before VAT", value: 5e9, low: 4.5e9, high: 5e9,
    });
  });

  it("shows the effects before the ranges, which can take a minute", async () => {
    let answer: () => void = () => undefined;
    const all = new Promise<void>((resolve) => { answer = resolve; });
    vi.mocked(getSensitivity).mockImplementation((id) => all.then(() => sensitivityOf(FIGURES[id])));
    compare();
    expect(await line("Tenth 1 (lowest incomes)")).toEqual(["-€100", "-€200", "-€100"]);
    expect(screen.getByText(/^Ranges being computed/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Export CSV" })).toBeDisabled(); // it would lack them
    answer();
    await waitFor(() => { expect(screen.queryByText(/^Ranges being computed/)).not.toBeInTheDocument(); });
    expect((await line("Tenth 1 (lowest incomes)"))[0]).toBe("-€100from -€100 to -€90");
    expect(screen.getByRole("button", { name: "Export CSV" })).toBeEnabled();
  });

  it("folds a long list of values, those that differ first", async () => {
    const [shared, rates] = [["Second rate: 30%", "Third rate: 41%", "Fourth rate: 45%"], { "run-a": "First rate: 11%", "run-b": "First rate: 12%" }];
    render(<RunsCompared runs={Object.entries(rates).map(([id, rate]) => {
      const values = [...shared, rate];
      return { id, label: id, computed: values.join(" · "), values };
    })} />);
    const header = await screen.findByRole("columnheader", { name: /^run-b First/ });
    expect(header).toHaveTextContent("run-bFirst rate: 12% and 3 more");
    await userEvent.click(within(header).getByRole("button", { name: "and 3 more" }));
    expect(header).toHaveTextContent("run-bSecond rate: 30% · Third rate: 41% · Fourth rate: 45% · First rate: 12% Show less");
  });

  it("does not compare runs that do not start from the same point", async () => {
    serve(withB({ comparedWith: "none" }));
    compare();
    expect(
      await screen.findByText(
        /cannot be compared: Policy A is compared with today's law \(€44.6 per tonne\), Policy B is compared with no carbon tax/,
      ),
    ).toBeInTheDocument();
    expect(screen.queryByText("Policy B minus Policy A")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Export CSV" })).not.toBeInTheDocument();
  });

  it("compares two reforms of the income tax by their cost, and never one with a carbon tax", async () => {
    const reform: Partial<Figures> = { comparedWith: "law_before", tenthsBy: "income_per_part", effects: { central: [0, 200], survey: [0, 180] } };
    serve(withB(reform));
    const { unmount } = compare();
    expect(await screen.findByRole("alert")).toHaveTextContent(/^These runs cannot be compared: .*\(households, tax households\)/);
    unmount();

    serve({ ...withB(reform), "run-a": { ...FIGURES["run-a"], ...reform, effects: { central: [0, 100], survey: [0, 90] } } });
    compare();
    expect(await line("Cost to the State (below zero, a gain)")).toEqual([
      "€1,000from €900 to €1,000", "€2,000from €1,800 to €2,000", "+€1,000from +€900 to +€1,000",
    ]);
    expect(screen.queryByText("Change in the State budget, before VAT")).not.toBeInTheDocument();
  });

  it("compares an energy voucher with a carbon tax when both are measured from today's law", async () => {
    serve(withB({ policyTypes: ["energy_voucher"] }));
    const { unmount } = compare();
    expect(await screen.findByText(/^Compared with today's law/)).toHaveTextContent(
      "the carbon tax of today and the energy voucher of today. The policies replace it. Each run only replaces the part of the law that its policies change.",
    );
    expect(await line("Households entitled to the voucher")).toEqual(["—", "20", "—"]);
    // No range where there is no figure
    expect(await line("Tax paid by households, before VAT")).toEqual(["€5.0 bnfrom €4.5 bn to €5.0 bn", "—", "—"]);
    unmount();

    serve(withB({ policyTypes: ["energy_voucher"], comparedWith: "none" }));
    compare();
    expect(await screen.findByText(/Policy B is compared with no energy voucher/)).toBeInTheDocument();
  });

  it("gives no State budget for a file without weights", async () => {
    serve(withB({ weighted: false }));
    compare();
    expect(await screen.findByText("Policy B minus Policy A")).toBeInTheDocument();
    expect(screen.queryByText(/^Change in the State budget/)).not.toBeInTheDocument();
  });

  it("takes the first run as the reference", async () => {
    compare(["run-b", "run-a"]);
    expect(await screen.findByText("Policy A minus Policy B")).toBeInTheDocument();
    expect((await line("Tenth 1 (lowest incomes)"))[2]).toBe("+€100from +€90 to +€100");
  });

  it("warns when the populations differ, and gives no range for the difference", async () => {
    serve(withB({ population: "other" }));
    compare();
    expect(await screen.findByText(/different populations/)).toBeInTheDocument();
    expect((await line("Tenth 1 (lowest incomes)"))[2]).toBe("-€100");
  });

  it("says when households buy cars and heating in one run only", async () => {
    serve(withB({ purchases: true }));
    compare();
    expect(await screen.findByText(/buy cars and heating systems in Policy B only/)).toBeInTheDocument();
  });

  it("says when the runs do not sort households in the same way", async () => {
    serve(withB({ tenthsBy: "standard_of_living" }));
    compare();
    expect(await screen.findByText(/do not sort households in the same way/)).toBeInTheDocument();
  });

  it("still compares runs without a range, and says so", async () => {
    vi.mocked(getSensitivity).mockRejectedValue(new ApiError({ why: "no variants", fix: "" }));
    compare();
    expect(await line("Tenth 1 (lowest incomes)")).toEqual(["-€100", "-€200", "-€100"]);
    expect(screen.getByText(/No range for Policy A: no variants\./)).toBeInTheDocument();
  });

  it("names the run that has no effect to show", async () => {
    vi.mocked(getEffects).mockRejectedValue(new ApiError({ why: "no household income", fix: "" }));
    compare();
    expect(await screen.findByText(/Policy A: no household income/)).toBeInTheDocument();
  });

  it("only compares years that every run has", async () => {
    serve({ ...withB({ years: [2027, 2028] }), "run-a": { ...FIGURES["run-a"], years: [2026, 2027] } });
    compare();
    const years = within(await screen.findByLabelText("Year compared")).getAllByRole("option");
    expect(years.map((option) => option.textContent)).toEqual(["2027"]);
  });

  it("says when the runs have no year in common", async () => {
    serve(withB({ years: [2030] }));
    compare();
    expect(await screen.findByText(/no year in common/)).toBeInTheDocument();
  });
});
