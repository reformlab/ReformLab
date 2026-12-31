// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/indicators", () => ({ getInvestment: vi.fn() }));

import { text } from "@/__tests__/mock-library";
import { ApiError } from "@/api/client";
import { getInvestment } from "@/api/indicators";
import type { InvestmentResponse } from "@/api/types";
import { RunEquipment } from "@/components/simulation/RunEquipment";

const byTenth = (key: string, values: number[]) =>
  Object.fromEntries(Array.from({ length: 10 }, (_, i) => [`${key}_d${i + 1}`, values.map((value) => value * (i + 1))]));

const equipment = {
  data: {
    equipment: ["electric_cars", "gas_homes", "electric_cars", "gas_homes"],
    year: [2026, 2026, 2030, 2030],
    policies: [2.81, 33.89, 5.09, 31.32],
    current_law: [2.81, 33.89, 5.03, 31.51],
    lowest: [2.8, 32.34, 5.04, 27.39],
    highest: [2.82, 34.79, 6.83, 33.9],
    effect: [0, 0, 0.06, -0.19],
    effect_lowest: [0, 0, 0.02, -0.4],
    effect_highest: [0, 0, 0.08, 0],
    ...byTenth("policies", [0.5, 30, 0.9, 29]),
    ...byTenth("current_law", [0.5, 30, 0.8, 29.5]),
  },
  metadata: {
    current_law_rate: 44.6,
    names: { electric_cars: text("Electric cars, among cars owned"), gas_homes: text("Homes heated with gas"), oil_homes: text("Homes heated with oil") },
    barriers: [{
      name: "landlords", role: text("What some households leave out"), label: text("Landlords who do not count the bill"),
      unit: text("% of rented homes"), value: 100, source: text("No source found"), assumption: text("All landlords."), tested_range: [0, 100],
    }],
    checks: [text("8.8% of heat pumps predicted, 18.7% observed.")],
    by_group: [text("Do not compare groups here.")],
    assumptions: [text("Neither the price of the new car nor the energy it saves.")],
  },
} as InvestmentResponse;

describe("RunEquipment", () => {
  beforeEach(() => { vi.mocked(getInvestment).mockResolvedValue(equipment); });

  it("compares the policy with today's law for the chosen year, with a range", async () => {
    render(<RunEquipment runId="run-1" year={2030} tax />);
    const row = within((await screen.findByText("Electric cars, among cars owned", { selector: "td" })).closest("tr")!);
    expect(row.getAllByRole("cell").slice(1).map((cell) => cell.textContent)).toEqual(["5.03%", "5.09%", "5.04% to 6.83%", "+0.06", "+0.02 to +0.08"]);
    expect(screen.getByText(/carbon tax of €44.6 per tonne/)).toBeInTheDocument();
    expect(screen.getByText("Neither the price of the new car nor the energy it saves.")).toBeInTheDocument();
  });

  it("says beside the result which check fails, which assumption has no source, and what not to read by tenth", async () => {
    render(<RunEquipment runId="run-1" year={2030} tax />);
    const barrier = (await screen.findByText("Landlords who do not count the bill")).closest("li");
    expect(barrier).toHaveTextContent(/assumption.*100 \(% of rented homes\).*0 to 100.*No source found/);
    // Open with a tax, which moves what households own. Folded with an aid alone
    expect(barrier?.closest("details")).toHaveAttribute("open");
    expect(screen.getByText("8.8% of heat pumps predicted, 18.7% observed.").closest("details")).toHaveAttribute("open");
    expect(screen.getByText("Do not compare groups here.").closest("details")).toHaveTextContent("By tenth of income");
  });

  it("lists every year, and cars and heating by tenth", async () => {
    render(<RunEquipment runId="run-1" year={2030} tax />);
    const years = within((await screen.findByText("Every year")).closest("details")!);
    expect(years.getByText("2026").closest("tr")).toHaveTextContent("20262.81%33.89%—");
    const tenths = within(screen.getByText("By tenth of income").closest("details")!);
    expect(tenths.getByText("10").closest("tr")).toHaveTextContent("108.00%9.00%295.00%290.00%");
  });

  it("says why there is nothing to show", async () => {
    vi.mocked(getInvestment).mockRejectedValue(new ApiError({ what: "w", why: "It was run without them", fix: "f" }));
    render(<RunEquipment runId="run-1" year={2030} tax />);
    expect(await screen.findByText(/It was run without them/)).toBeInTheDocument();
  });
});
