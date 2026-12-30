// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Tests for ResultsOverviewScreen: it shows the last real run, and never a made-up figure. */

import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

vi.mock("@/api/results", () => ({ getResult: vi.fn() }));
vi.mock("@/components/simulation/RunEffects", () => ({
  RunEffects: ({ runId }: { runId: string }) => <p>effects of {runId}</p>,
}));

import { getResult } from "@/api/results";
import type { ResultDetailResponse, ResultListItem } from "@/api/types";
import { ResultsOverviewScreen } from "@/components/screens/ResultsOverviewScreen";

function makeRun(overrides: Partial<ResultListItem> = {}): ResultListItem {
  return {
    run_id: "abcd1234-5678-90ab-cdef-123456789012",
    timestamp: "2026-03-22T12:00:00Z",
    run_kind: "scenario",
    start_year: 2025,
    end_year: 2027,
    row_count: 30,
    status: "completed",
    data_available: true,
    keep: "households",
    template_name: "Carbon Tax — With Dividend",
    policy_type: "carbon_tax",
    portfolio_name: null,
    ...overrides,
  };
}

function makeDetail(overrides: Partial<ResultDetailResponse> = {}): ResultDetailResponse {
  return {
    ...makeRun(),
    population_id: null,
    seed: null,
    manifest_id: "manifest-1",
    scenario_id: "scenario-1",
    adapter_version: "1.0.0",
    started_at: "2026-03-22T11:59:00Z",
    finished_at: "2026-03-22T12:00:00Z",
    columns: null,
    column_count: null,
    ...overrides,
  };
}

function setup(run: ResultListItem | null = makeRun()) {
  const actions = {
    onCompare: vi.fn(),
    onRunAgain: vi.fn(),
    onExportCsv: vi.fn(),
    onExportParquet: vi.fn(),
  };
  const view = render(<ResultsOverviewScreen run={run} {...actions} />);
  return {
    ...actions,
    show: (next: ResultListItem) => { view.rerender(<ResultsOverviewScreen run={next} {...actions} />); },
  };
}

const tab = (name: RegExp) => screen.getByRole("tab", { name });
const button = (name: RegExp) => screen.getByRole("button", { name });

describe("ResultsOverviewScreen", () => {
  beforeEach(() => { vi.mocked(getResult).mockReset(); });

  it("shows no figure before the first run, and leads to the simulation", async () => {
    const { onRunAgain } = setup(null);
    expect(screen.getByText(/nothing has been run yet/i)).toBeInTheDocument();
    expect(screen.queryByText(/effects of/)).not.toBeInTheDocument();
    await userEvent.click(button(/go to the simulation/i));
    expect(onRunAgain).toHaveBeenCalledOnce();
  });

  it("identifies the run and shows its effects", () => {
    setup();
    expect(screen.getByTitle("abcd1234-5678-90ab-cdef-123456789012")).toBeInTheDocument();
    expect(screen.getByLabelText(/copy full run ID/i)).toBeInTheDocument();
    expect(screen.getByText("Carbon Tax — With Dividend")).toBeInTheDocument();
    expect(screen.getByText("2025–2027")).toBeInTheDocument();
    expect(screen.getByText("completed")).toBeInTheDocument();
    expect(tab(/overview/i)).toHaveAttribute("data-state", "active");
    expect(screen.getByText("effects of abcd1234-5678-90ab-cdef-123456789012")).toBeInTheDocument();
  });

  it("shows neither effects nor exports for a failed run", async () => {
    setup(makeRun({ status: "failed" }));
    expect(screen.getByText("failed")).toBeInTheDocument();
    expect(screen.getByText(/did not complete/i)).toBeInTheDocument();
    expect(screen.queryByText(/effects of/)).not.toBeInTheDocument();
    await userEvent.click(tab(/data & export/i));
    expect(button(/export csv/i)).toBeDisabled();
    expect(button(/export parquet/i)).toBeDisabled();
  });

  it("calls the matching action for each button", async () => {
    const actions = setup();
    await userEvent.click(button(/compare runs/i));
    await userEvent.click(button(/run again/i));
    await userEvent.click(tab(/data & export/i));
    await userEvent.click(button(/export csv/i));
    await userEvent.click(button(/export parquet/i));
    for (const action of ["onCompare", "onRunAgain", "onExportCsv", "onExportParquet"] as const) {
      expect(actions[action]).toHaveBeenCalledOnce();
    }
  });

  describe("Detail tab", () => {
    it("loads the detail once, on first opening, behind a skeleton", async () => {
      vi.mocked(getResult).mockResolvedValue(makeDetail());
      setup();
      expect(getResult).not.toHaveBeenCalled();
      await userEvent.click(tab(/detail/i));
      expect(await screen.findByRole("tab", { name: /manifest/i })).toBeInTheDocument();
      await userEvent.click(tab(/overview/i));
      await userEvent.click(tab(/detail/i));
      expect(getResult).toHaveBeenCalledOnce();
    });

    it("shows a skeleton while loading, then says when the detail is unavailable", async () => {
      let fail: (error: Error) => void = () => {};
      vi.mocked(getResult).mockReturnValue(new Promise((_, reject) => { fail = reject; }));
      setup();
      await userEvent.click(tab(/detail/i));
      expect(screen.getByText("Loading detail")).toBeInTheDocument();
      fail(new Error("gone"));
      expect(await screen.findByText("Detail unavailable.")).toBeInTheDocument();
    });

    it("loads again when another run is shown", async () => {
      vi.mocked(getResult).mockImplementation((id) => Promise.resolve(makeDetail({ run_id: id })));
      const { show } = setup(makeRun({ run_id: "run-A" }));
      await userEvent.click(tab(/detail/i));
      await waitFor(() => { expect(getResult).toHaveBeenCalledWith("run-A"); });
      show(makeRun({ run_id: "run-B" }));
      await userEvent.click(tab(/overview/i));
      await userEvent.click(tab(/detail/i));
      await waitFor(() => { expect(getResult).toHaveBeenLastCalledWith("run-B"); });
    });
  });
});
