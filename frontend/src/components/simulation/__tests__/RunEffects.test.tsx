// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

vi.mock("@/api/indicators", () => ({ getEffects: vi.fn(), getSensitivity: vi.fn() }));

import { ApiError } from "@/api/client";
import { getEffects, getSensitivity } from "@/api/indicators";
import { RunEffects } from "@/components/simulation/RunEffects";
import type { EffectsResponse, SensitivityResponse } from "@/api/types";

beforeAll(() => {
  globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} };
});

// Two tenths and two years; the second year doubles the first.
const effects: EffectsResponse = {
  data: {
    year: [2026, 2026, 2026, 2027, 2027, 2027],
    decile: [0, 1, 2, 0, 1, 2],
    households: [20_000_000, 10_000_000, 10_000_000, 20_000_000, 10_000_000, 10_000_000],
    mean_income: [30_000, 20_000, 40_000, 30_000, 20_000, 40_000],
    mean_effect: [0, 80, -80, 0, 160, -160],
    revenue: [5.5e9, 5.5e9, 5.5e9, 11e9, 11e9, 11e9],
  },
  metadata: { population_name: "French households, 2017", population_years: [2017], weighted: true },
};
const sensitivity: SensitivityResponse = {
  data: {
    year: [2026, 2026, 2027, 2027],
    variant: ["central", "survey", "central", "survey"],
    label: ["Inputs unchanged", "Energy use as declared", "Inputs unchanged", "Energy use as declared"],
    source: ["population file", "S1", "population file", "S1"],
    revenue: [5.5e9, 4.6e9, 11e9, 9.2e9],
    mean_effect_d0: [0, 0, 0, 0],
    mean_effect_d1: [80, 65, 160, 130],
    mean_effect_d2: [-80, -65, -160, -130],
  },
  metadata: { population_id: "fr-deciles-2017" },
};

describe("RunEffects", () => {
  beforeEach(() => {
    vi.mocked(getEffects).mockResolvedValue(effects);
    vi.mocked(getSensitivity).mockResolvedValue(sensitivity);
  });

  it("shows the effect of the chosen year with its range", async () => {
    render(<RunEffects runId="run-1" />);
    expect(await screen.findByText("€5.5 bn", { selector: "p" })).toBeInTheDocument();
    expect(await screen.findByText("from €4.6 bn to €5.5 bn")).toBeInTheDocument();
    expect(screen.getByText("from +€65 to +€80")).toBeInTheDocument();
    expect(screen.getByText("from -€80 to -€65")).toBeInTheDocument();
    expect(screen.getByText(/not a confidence interval/)).toBeInTheDocument();
    expect(screen.getByText(/Compared with no carbon tax at all, not with today's law/)).toBeInTheDocument();
    expect(screen.getByText(/VAT on the tax is not counted/)).toBeInTheDocument();
    expect(screen.getByText(/estimates for 2017, whatever the year simulated/)).toBeInTheDocument();

    await userEvent.selectOptions(screen.getByLabelText("Year shown"), "2027");
    expect(screen.getByText("from +€130 to +€160")).toBeInTheDocument();
  });

  it("says why there is no range, and keeps the effect", async () => {
    const why = "Population 'x' documents no alternative inputs";
    vi.mocked(getSensitivity).mockRejectedValue(
      new ApiError({ error: "", what: "No range", why, fix: "", status_code: 422 }),
    );
    render(<RunEffects runId="run-1" />);
    expect(await screen.findByText(new RegExp(`No uncertainty range: ${why}`))).toBeInTheDocument();
    expect(screen.getAllByText("+€80").length).toBeGreaterThan(0);
    expect(screen.queryByText(/^from /)).not.toBeInTheDocument();
  });

  it("does not present the revenue of a sample as national", async () => {
    vi.mocked(getEffects).mockResolvedValue({ ...effects, metadata: { ...effects.metadata, weighted: false } });
    render(<RunEffects runId="run-1" />);
    expect(await screen.findByText("Tax paid by the households of the file, before VAT")).toBeInTheDocument();
  });

  it("warns only when the groups do not hold a tenth of the households each", async () => {
    const { unmount } = render(<RunEffects runId="run-1" />); // two groups
    expect(await screen.findByRole("alert")).toHaveTextContent("do not hold a tenth of the households each");
    unmount();

    vi.mocked(getSensitivity).mockRejectedValue(new Error("no variants"));
    const groups = Array.from({ length: 11 }, (_, decile) => decile);
    vi.mocked(getEffects).mockResolvedValue({
      ...effects,
      data: {
        year: groups.map(() => 2026),
        decile: groups,
        households: groups.map((decile) => (decile === 0 ? 100 : 10)),
        mean_income: groups.map(() => 30_000),
        mean_effect: groups.map(() => -80),
        revenue: groups.map(() => 8_000),
      },
    });
    render(<RunEffects runId="run-1" />);
    expect(await screen.findByText("Figures by tenth")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("shows no figure when the run has none", async () => {
    vi.mocked(getEffects).mockRejectedValue(new Error("no household income"));
    render(<RunEffects runId="run-1" />);
    await waitFor(() => { expect(screen.getByText(/not available: no household income/)).toBeInTheDocument(); });
    expect(screen.queryByText(/€/)).not.toBeInTheDocument();
  });
});
