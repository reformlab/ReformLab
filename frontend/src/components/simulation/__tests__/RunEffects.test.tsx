// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

vi.mock("@/api/indicators", () => ({ getEffects: vi.fn(), getEffectsByColumn: vi.fn(), getSensitivity: vi.fn() }));
vi.mock("@/components/simulation/RunEquipment", () => ({
  RunEquipment: ({ year }: { year: number }) => <p>Equipment of {year}</p>,
}));

import { mockPolicy, text } from "@/__tests__/mock-library";
import { ApiError } from "@/api/client";
import { getEffects, getEffectsByColumn, getSensitivity } from "@/api/indicators";
import { RunEffects } from "@/components/simulation/RunEffects";
import type { EffectsResponse, GroupColumn, SensitivityResponse } from "@/api/types";

const [UNCHANGED, DECLARED] = [text("Inputs unchanged"), text("Energy use as declared")];
/** Only a reform of the income tax shows how many gain and lose. */
const nobody = (rows: number) => {
  const [zero, none] = [Array.from({ length: rows }, () => 0), Array.from({ length: rows }, () => null)];
  return { winners: zero, losers: zero, mean_gain: none, mean_loss: none };
};
// Two tenths and two years; the second year doubles the first.
const effects: EffectsResponse = {
  data: {
    year: [2026, 2026, 2026, 2027, 2027, 2027],
    decile: [0, 1, 2, 0, 1, 2],
    households: [20_000_000, 10_000_000, 10_000_000, 20_000_000, 10_000_000, 10_000_000],
    mean_income: [30_000, 20_000, 40_000, 30_000, 20_000, 40_000],
    mean_effect: [0, 80, -80, 0, 160, -160],
    ...nobody(6),
    revenue: [5.5e9, 5.5e9, 5.5e9, 11e9, 11e9, 11e9],
    spending: Array.from({ length: 6 }, () => null),
    budget: [-2.1e9, -2.1e9, -2.1e9, 3.2e9, 3.2e9, 3.2e9],
  },
  metadata: {
    population_name: text("French households, 2017"),
    population_years: [2017],
    weighted: true,
    unit: "household",
    official_cost: null,
    policy_types: ["carbon_tax"],
    policy_names: ["carbon tax"],
    law_names: ["the carbon tax already in fuel prices"],
    payments: [],
    compared_with: "current_law",
    energy_voucher: null,
    current_law_rate: 44.6,
    investment_decisions: false,
    tenths_by: "income",
    keep: "households",
    group_columns: [],
  },
};
const sensitivity: SensitivityResponse = {
  data: {
    year: [2026, 2026, 2027, 2027],
    variant: ["central", "survey", "central", "survey"],
    label: [UNCHANGED, DECLARED, UNCHANGED, DECLARED],
    source: ["population file", "S1", "population file", "S1"].map((source) => text(source)),
    revenue: [5.5e9, 4.6e9, 11e9, 9.2e9],
    budget: [-2.1e9, -1.7e9, 3.2e9, 2.6e9],
    spending: [null, null, null, null],
    entitled_households: [null, null, null, null],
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
    render(<RunEffects runId="run-1" policies={[mockPolicy("Carbon tax", 80)]} />);
    expect(await screen.findByText("€5.5 bn", { selector: "p" })).toBeInTheDocument();
    expect(await screen.findByText("from €4.6 bn to €5.5 bn")).toBeInTheDocument();
    expect(screen.getByText("from +€65 to +€80")).toBeInTheDocument();
    expect(screen.getByText("from -€80 to -€65")).toBeInTheDocument();
    expect(screen.getByText(/not a confidence interval/)).toBeInTheDocument();
    expect(screen.getByText(/VAT on the tax is not counted/)).toBeInTheDocument();
    expect(screen.getByText(/estimates for 2017, whatever the year simulated/)).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "0.40%" })).toBeInTheDocument(); // €80 of €20,000

    await userEvent.selectOptions(screen.getByLabelText("Year shown"), "2027");
    expect(screen.getByText("from +€130 to +€160")).toBeInTheDocument();
  });

  it("shows what households hold only when the run simulates their purchases", async () => {
    const { rerender } = render(<RunEffects runId="run-1" policies={[mockPolicy("Carbon tax", 80)]} />);
    await screen.findByText(/Incomes and energy use are estimates for 2017/);
    expect(screen.queryByText("Equipment of 2026")).not.toBeInTheDocument();

    vi.mocked(getEffects).mockResolvedValue({ ...effects, metadata: { ...effects.metadata, investment_decisions: true } });
    rerender(<RunEffects runId="run-2" policies={[mockPolicy("Carbon tax", 80)]} />);
    expect(await screen.findByText("Equipment of 2026")).toBeInTheDocument();
    expect(screen.getByText(/Incomes, distances driven and needs for heating are estimates for 2017/)).toBeInTheDocument();
  });

  it("says that it starts from today's law, and what the State gains or loses", async () => {
    render(<RunEffects runId="run-1" policies={[mockPolicy("Carbon tax", 80)]} />);
    expect(await screen.findByText(/Compared with today's law, the same .*: the carbon tax already in fuel prices\..* Today's carbon tax is €44.6 per tonne/)).toBeInTheDocument();
    expect(screen.getByText(/minus income under today's law/)).toBeInTheDocument();
    expect(screen.getByText("Income under today's law")).toBeInTheDocument();
    expect(await screen.findByText("from -€2.1 bn to -€1.7 bn")).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Year shown"), "2027");
    expect(screen.getByText("+€3.2 bn", { selector: "p" })).toBeInTheDocument();
  });

  it("says what a policy that nobody foresaw pays, without a word of the carbon tax", async () => {
    const payments = [{ column: "paid_rent_aid" as const, name: text("Rent aid paid") }];
    const metadata = {
      ...effects.metadata, policy_types: ["rent_aid"], policy_names: ["rent aid"], law_names: ["the rent aid of today"], payments, current_law_rate: null,
    };
    const none = effects.data.year.map(() => null);
    vi.mocked(getEffects).mockResolvedValue({ data: { ...effects.data, revenue: none, paid_rent_aid: none.map(() => 2.1e9) }, metadata });
    vi.mocked(getSensitivity).mockResolvedValue({ ...sensitivity, data: { ...sensitivity.data, paid_rent_aid: [2.1e9, 1.7e9, 2.1e9, 1.7e9] } });
    const { container } = render(<RunEffects runId="run-1" policies={[]} />);
    expect(await screen.findByText("from €1.7 bn to €2.1 bn")).toBeInTheDocument();
    expect(container).toHaveTextContent("Rent aid paid€2.1 bn");
    expect(screen.getByText("Change in the State budget with each input")).toBeInTheDocument();
    expect(screen.getByText(/^Not verified/)).toBeInTheDocument();
    expect(container.textContent?.match(/VAT|who pays|carbon|tax paid|voucher|paid to households/gi)).toBeNull();
  });

  it("says when it starts from no carbon tax", async () => {
    const metadata = { ...effects.metadata, compared_with: "none" as const, current_law_rate: null };
    vi.mocked(getEffects).mockResolvedValue({ ...effects, metadata });
    render(<RunEffects runId="run-1" policies={[mockPolicy("Carbon tax", 80)]} />);
    expect(await screen.findByText(/Compared with no carbon tax, not with today's law: the carbon tax already in fuel prices/)).toBeInTheDocument();
    expect(screen.getByText("Income with no carbon tax")).toBeInTheDocument();
    expect(screen.queryByText(/State budget/)).not.toBeInTheDocument();
  });

  it("says why there is no range, and keeps the effect", async () => {
    const why = "Population 'x' documents no alternative inputs";
    vi.mocked(getSensitivity).mockRejectedValue(
      new ApiError({ what: "No range", why, fix: "" }),
    );
    render(<RunEffects runId="run-1" policies={[mockPolicy("Carbon tax", 80)]} />);
    expect(await screen.findByText(new RegExp(`No uncertainty range: ${why}`))).toBeInTheDocument();
    expect(screen.getAllByText("+€80").length).toBeGreaterThan(0);
    expect(screen.queryByText(/^from /)).not.toBeInTheDocument();
  });

  it("names the input that gives each end of the range", async () => {
    render(<RunEffects runId="run-1" policies={[mockPolicy("Carbon tax", 80)]} />);
    const row = (await screen.findByText("Tenth 1 (lowest incomes)", { selector: "td, th" })).closest("tr");
    expect(row).toHaveTextContent("Tenth 1 (lowest incomes)+€65: Energy use as declared+€80: Inputs unchanged");
  });

  it("does not present the revenue of a sample as national", async () => {
    vi.mocked(getEffects).mockResolvedValue({ ...effects, metadata: { ...effects.metadata, weighted: false } });
    render(<RunEffects runId="run-1" policies={[mockPolicy("Carbon tax", 80)]} />);
    expect(await screen.findByText("Tax paid by the households of the file, before VAT", { selector: "p" })).toBeInTheDocument();
  });

  it("warns only when the groups do not hold a tenth of the households each", async () => {
    const { unmount } = render(<RunEffects runId="run-1" policies={[mockPolicy("Carbon tax", 80)]} />); // two groups
    expect(await screen.findByRole("alert")).toHaveTextContent("do not hold a tenth of the households each");
    expect(screen.getByText(/Tenth 1 has the lowest incomes, tenth 2 the highest\.$/)).toBeInTheDocument();
    expect(screen.queryByText(/tenth 10|\(10\)/)).not.toBeInTheDocument();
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
        ...nobody(11),
        revenue: groups.map(() => 8_000),
        spending: groups.map(() => null),
        budget: groups.map(() => 8_000),
      },
    });
    render(<RunEffects runId="run-1" policies={[mockPolicy("Carbon tax", 80)]} />);
    expect(await screen.findByText("Figures by tenth")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("shows the effects by a column that the run kept, without a range", async () => {
    const group_columns: GroupColumn[] = [
      { name: "tenure", meaning: text("Owner or tenant"), labels: { owner: text("Owner of the home") } },
      { name: "zone", meaning: null, labels: {} },
    ];
    vi.mocked(getEffects).mockResolvedValue({
      ...effects, metadata: { ...effects.metadata, tenths_by: "standard_of_living", keep: "groups", group_columns },
    });
    vi.mocked(getEffectsByColumn).mockResolvedValue({
      data: {
        year: [2026, 2026, 2027, 2027],
        tenure: ["owner", null, "owner", null],
        households: [12_000_000, 8_000_000, 12_000_000, 8_000_000],
        mean_income: [35_000, 22_000, 35_000, 22_000],
        mean_effect: [-120, 180, -240, 360],
      },
      warnings: [text("Do not conclude by tenure")],
    });
    render(<RunEffects runId="run-1" policies={[mockPolicy("Carbon tax", 80)]} />);
    expect(await screen.findByText("Tenth 1 (lowest standard of living)", { selector: "p" })).toBeInTheDocument();
    expect(screen.getByText(/income divided by the consumption units/)).toBeInTheDocument();

    await userEvent.selectOptions(screen.getByLabelText("By"), "Owner or tenant");
    expect(getEffectsByColumn).toHaveBeenCalledWith("run-1", "tenure");
    expect(await screen.findByRole("cell", { name: "-€120" })).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "Owner of the home" })).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "not known" })).toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "Range" })).not.toBeInTheDocument();
    expect(screen.getByText(/no range by group/)).toBeInTheDocument();
    expect(screen.getByText("Do not conclude by tenure")).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Year shown"), "2027");
    expect(screen.getByRole("cell", { name: "+€360" })).toBeInTheDocument();

    // From one column to another: the page waits for the answer, it does not read the former one
    vi.mocked(getEffectsByColumn).mockResolvedValue({
      data: { year: [2027], zone: ["north"], households: [20_000_000], mean_income: [30_000], mean_effect: [-55] },
      warnings: [],
    });
    await userEvent.selectOptions(screen.getByLabelText("By"), "zone");
    expect(await screen.findByRole("cell", { name: "north" })).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "-€55" })).toBeInTheDocument();
    expect(screen.queryByText("Do not conclude by tenure")).not.toBeInTheDocument();
  });

  it("offers no choice of groups when the run has only tenths, and says how they are sorted", async () => {
    render(<RunEffects runId="run-1" policies={[mockPolicy("Carbon tax", 80)]} />);
    expect(await screen.findByText("Tenth 1 (lowest incomes)", { selector: "p" })).toBeInTheDocument();
    expect(screen.getByText(/this population does not give their consumption units/)).toBeInTheDocument();
    expect(screen.queryByLabelText("By")).not.toBeInTheDocument();
  });

  it("shows no figure when the run has none", async () => {
    vi.mocked(getEffects).mockRejectedValue(new ApiError({ why: "no household income", fix: "" }));
    render(<RunEffects runId="run-1" policies={[mockPolicy("Carbon tax", 80)]} />);
    await waitFor(() => { expect(screen.getByText(/not available: no household income/)).toBeInTheDocument(); });
    expect(screen.queryByText(/€/)).not.toBeInTheDocument();
  });
});
