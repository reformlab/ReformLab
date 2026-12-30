// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** From two runs to a file of figures: what the exported comparison contains. */

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, expect, it, vi } from "vitest";

vi.mock("@/api/indicators", () => ({ getEffects: vi.fn(), getSensitivity: vi.fn() }));

import { getEffects, getSensitivity } from "@/api/indicators";
import { effectsOf, sensitivityOf } from "@/components/comparison/__tests__/run-figures";
import { ComparisonDashboardScreen } from "@/components/screens/ComparisonDashboardScreen";
import { mockResultListItem, setupExportMocks, setupResizeObserver } from "./helpers";

beforeAll(() => {
  setupResizeObserver();
  setupExportMocks();
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
});

it("exports the figures of the runs compared, with their ranges", async () => {
  const figures = {
    effects: { central: [-100.5, 200] as [number, number], survey: [-90, 180] as [number, number] },
    revenue: { central: 5e9, survey: 4.5e9 },
  };
  vi.mocked(getEffects).mockResolvedValue(effectsOf(figures));
  vi.mocked(getSensitivity).mockResolvedValue(sensitivityOf(figures));
  render(
    <ComparisonDashboardScreen
      results={["run-a", "run-b"].map((id) => mockResultListItem({ run_id: id, template_name: `Tax, ${id}` }))}
      onBack={vi.fn()}
      activeScenarioId={null}
    />,
  );
  for (const box of screen.getAllByRole("checkbox")) await userEvent.click(box);
  await userEvent.click(screen.getByRole("button", { name: "Compare 2 Runs" }));
  await userEvent.click(await screen.findByRole("button", { name: /export csv/i }));

  const file = vi.mocked(URL.createObjectURL).mock.lastCall?.[0] as Blob;
  const text = await new Promise<string>((resolve) => {
    const reader = new FileReader();
    reader.onload = () => { resolve(String(reader.result)); };
    reader.readAsText(file);
  });
  const lines = text.split("\n");
  expect(lines[0]).toBe("run,run_id,compared_with,year,line,value,low,high");
  expect(lines[1]).toBe('"Tax, run-a",run-a,today\'s law (€44.6 per tonne),2026,"Tax paid by households, before VAT",5000000000,4500000000,5000000000');
  // A loss stays a number that a spreadsheet can add up.
  expect(lines[2]).toMatch(/^"Tax, run-a",run-a,today's law \(€44\.6 per tonne\),2026,"Change in the State budget, before VAT",/);
  expect(lines[4]).toBe('"Tax, run-a",run-a,today\'s law (€44.6 per tonne),2026,Tenth 1 (lowest incomes),-100.5,-100.5,-90');
  expect(lines).toHaveLength(1 + 2 * 13);
});
