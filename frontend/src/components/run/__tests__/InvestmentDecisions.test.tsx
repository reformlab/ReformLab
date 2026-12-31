// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { text } from "@/__tests__/mock-library";
import type { InvestmentDecisions as Description } from "@/api/types";
import { InvestmentDecisions } from "@/components/run/InvestmentDecisions";

const description: Description = {
  available: true,
  why: null,
  first_year: 2023,
  parameters: [
    {
      name: "car_sensitivity",
      role: text("How buyers react to a cost"),
      label: text("How a cost of 1,000 euros changes the choice of a new car"),
      unit: text("change in log-odds"),
      value: [-0.045, -0.0152],
      source: text("IPP, table A4.1, https://www.ipp.eu/chapter.pdf, June 2026"),
      assumption: text("Measured between models of cars."),
      tested_range: [-0.081, -0.0152],
    },
    { name: "km_per_car", role: text("What the tax adds"), label: text("Distance driven"), unit: text("km"), value: 11000, source: text("SDES"), assumption: text("A new car is driven as much."), tested_range: null },
    { name: "vat", role: text("What the tax adds"), label: text("VAT paid on the carbon tax"), unit: text("%"), value: 20, source: text("SDES"), assumption: null, tested_range: null },
    { name: "gas_homes", role: text("What households own"), label: text("Homes heated with gas"), unit: text("%"), value: { "2023": 35.79, "2024": 35.14 }, source: text("CEREN"), assumption: null, tested_range: null },
    { name: "aid", role: text("What each option costs"), label: text("Aid"), unit: text("EUR"), value: { modest: 8360, "2023": 2730 }, source: text("Guide"), assumption: null, tested_range: null },
  ],
  words: { modest: text("modest incomes") },
  assumptions: [text("The effect on income counts the carbon tax only.")],
};

function show(props: Partial<Parameters<typeof InvestmentDecisions>[0]> = {}) {
  const onChange = vi.fn();
  render(<InvestmentDecisions description={description} hasPopulation startYear={2026} enabled={false} onChange={onChange} {...props} />);
  return onChange;
}
const choice = () => screen.getByRole("checkbox", { name: /let households buy/i });

describe("InvestmentDecisions", () => {
  it("shows every value with its unit, source, range and assumption", async () => {
    const onChange = show();
    await userEvent.click(choice());
    expect(onChange).toHaveBeenCalledWith(true);

    expect(screen.getByText(/by tenth: -0.045 · -0.0152/)).toBeInTheDocument();
    expect(screen.getByText("Range tested: from -0.081 to -0.0152")).toBeInTheDocument();
    expect(screen.getByText("Measured between models of cars.")).toBeInTheDocument();
    expect(screen.getAllByText("assumption")).toHaveLength(2);
    expect(screen.getAllByText("No range tested for this value.")).toHaveLength(1);
    const reaction = screen.getByRole("heading", { name: "How buyers react to a cost" }).parentElement!;
    expect(within(reaction).getAllByRole("listitem")).toHaveLength(1);
    expect(screen.getByRole("link", { name: "www.ipp.eu" })).toHaveAttribute("href", "https://www.ipp.eu/chapter.pdf");
    expect(screen.getByText(/2023: 35.79 · 2024: 35.14/)).toBeInTheDocument();
    expect(screen.getByText(/2023: 2,730 · modest incomes: 8,360/)).toBeInTheDocument();
    expect(screen.getByText("The effect on income counts the carbon tax only.")).toBeInTheDocument();
  });

  it("says why they are not possible, and lets the user turn them off", async () => {
    const onChange = show({
      enabled: true,
      description: { available: false, why: text("This population does not describe cars."), first_year: null, parameters: [], words: {}, assumptions: [] },
    });
    expect(screen.getByRole("alert")).toHaveTextContent("This population does not describe cars.");
    await userEvent.click(choice());
    expect(onChange).toHaveBeenCalledWith(false);
  });

  it("cannot be turned on before the first year described", () => {
    show({ startYear: 2020 });
    expect(screen.getByText(/start in 2023 at the earliest/)).toBeInTheDocument();
    expect(choice()).toBeDisabled();
  });

  it("cannot be turned on without a population, nor while its description is unknown", () => {
    show({ hasPopulation: false, description: null });
    expect(screen.getByText("Choose a population first.")).toBeInTheDocument();
    expect(choice()).toBeDisabled();
  });
});
