// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

vi.mock("@/api/indicators", () => ({ getEffects: vi.fn(), getSensitivity: vi.fn() }));
vi.mock("@/components/simulation/RunEquipment", () => ({
  RunEquipment: ({ year }: { year: number }) => <p>Equipment of {year}</p>,
}));
// What it draws is tested apart, in RunViews.test.tsx
vi.mock("@/components/simulation/RunViews", () => ({
  RunViews: ({ runs, year, source, rangeOf }: RunViewsProps) =>
    <p>Views of {runs[0].id} in {year}. {source}. Tenth 1: {rangeOf?.(runs[0].id, "mean_effect_d1", year)?.join(" to ")}</p>,
}));

import { mockPolicy, text } from "@/__tests__/mock-library";
import { ApiError } from "@/api/client";
import { getEffects, getSensitivity } from "@/api/indicators";
import { RunEffects } from "@/components/simulation/RunEffects";
import type { RunViewsProps } from "@/components/simulation/RunViews";
import type { EffectsResponse, SensitivityResponse } from "@/api/types";

const TAX = "Tax paid by households, before VAT";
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
    family_benefits: null,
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

/** The figure of that name, with what is under it. */
const figure = async (name: string) => (await screen.findByText(name, { selector: "p" })).parentElement!;

const page = (runId = "run-1", limited = false) =>
  <RunEffects runId={runId} policies={[mockPolicy("Carbon tax", 80)]} source="Carbon tax" limited={limited} />;

describe("RunEffects", () => {
  beforeEach(() => {
    vi.mocked(getEffects).mockResolvedValue(effects);
    vi.mocked(getSensitivity).mockResolvedValue(sensitivity);
  });

  it("shows the effect of the chosen year with its range", async () => {
    render(page());
    expect(await figure(TAX)).toHaveTextContent("€5.5 bnfrom €4.6 bn to €5.5 bn");
    expect(screen.getByText(/not a confidence interval/)).toBeInTheDocument();
    expect(screen.getByText(/VAT on the tax is not counted/)).toBeInTheDocument();
    expect(screen.getByText(/estimates for 2017, whatever the year simulated/)).toBeInTheDocument();
    expect(screen.getByText("Views of run-1 in 2026. Carbon tax. Tenth 1: 65 to 80")).toBeInTheDocument();

    await userEvent.selectOptions(screen.getByLabelText("Year shown"), "2027");
    expect(await figure(TAX)).toHaveTextContent("€11.0 bnfrom €9.2 bn to €11.0 bn");
    expect(screen.getByText("Views of run-1 in 2027. Carbon tax. Tenth 1: 130 to 160")).toBeInTheDocument();
  });

  it("shows what households hold only when the run simulates their purchases", async () => {
    const { rerender } = render(page());
    await screen.findByText(/Incomes and energy use are estimates for 2017/);
    expect(screen.queryByText("Equipment of 2026")).not.toBeInTheDocument();

    vi.mocked(getEffects).mockResolvedValue({ ...effects, metadata: { ...effects.metadata, investment_decisions: true } });
    rerender(page("run-2"));
    expect(await screen.findByText("Equipment of 2026")).toBeInTheDocument();
    expect(screen.getByText(/Incomes, distances driven and needs for heating are estimates for 2017/)).toBeInTheDocument();
  });

  it("says that it starts from today's law, and what the State gains or loses", async () => {
    render(page());
    expect(await screen.findByText(/Compared with today's law, the same .*: the carbon tax already in fuel prices\..* Today's carbon tax is €44.6 per tonne/)).toBeInTheDocument();
    expect(await figure("Change in the State budget, before VAT")).toHaveTextContent("-€2.1 bnfrom -€2.1 bn to -€1.7 bn");
    await userEvent.selectOptions(screen.getByLabelText("Year shown"), "2027");
    expect(screen.getByText("+€3.2 bn", { selector: "p" })).toBeInTheDocument();
  });

  it("says what an aid costs, who pays it, and what is given and taken without changing a choice", async () => {
    const all = (value: number) => effects.data.year.map(() => value);
    const aid = { aid_cost: all(107e6), aid_cost_lowest: all(104e6), aid_cost_highest: all(111e6), aid_windfall: all(102e6) };
    const others = {
      aid_cost_energy_suppliers: all(-12e6), aid_cost_energy_suppliers_lowest: all(-15e6),
      aid_cost_energy_suppliers_highest: all(-9e6), aid_windfall_energy_suppliers: all(21e6),
      aid_withdrawn: all(0), aid_withdrawn_energy_suppliers: all(34e6),
    };
    vi.mocked(getEffects).mockResolvedValue({ ...effects, data: { ...effects.data, ...aid, ...others } });
    render(page());
    expect(await screen.findByText(
      "Aid from the State for what households choose: +€107 M in 2026, from +€104 M to +€111 M. " +
      "Up to €102 M more goes to households that would choose the same in the same year without this policy. " +
      "The rest of the cost comes from households whose choice changes.",
    )).toBeInTheDocument();
    expect(screen.getByText(
      "Aid from energy suppliers, outside the State budget, for what households choose: -€12 M in 2026, from -€15 M to -€9 M. " +
      "Up to €21 M more goes to households that would choose the same in the same year without this policy. " +
      "Up to €34 M is taken from households that still choose the same in the same year. " +
      "The rest of the cost comes from households whose choice changes.",
    )).toBeInTheDocument();
  });

  it("says what a policy that nobody foresaw pays, without a word of the carbon tax", async () => {
    const payments = [{ column: "paid_rent_aid" as const, name: text("Rent aid paid") }];
    const metadata = {
      ...effects.metadata, policy_types: ["rent_aid"], policy_names: ["rent aid"], law_names: ["the rent aid of today"], payments, current_law_rate: null,
    };
    const none = effects.data.year.map(() => null);
    vi.mocked(getEffects).mockResolvedValue({ data: { ...effects.data, revenue: none, paid_rent_aid: none.map(() => 2.1e9) }, metadata });
    vi.mocked(getSensitivity).mockResolvedValue({ ...sensitivity, data: { ...sensitivity.data, paid_rent_aid: [2.1e9, 1.7e9, 2.1e9, 1.7e9] } });
    const { container } = render(<RunEffects runId="run-1" policies={[]} source="" limited={false} />);
    await waitFor(async () => { expect(await figure("Rent aid paid")).toHaveTextContent("Rent aid paid€2.1 bnfrom €1.7 bn to €2.1 bn"); });
    expect(screen.getByText("Change in the State budget with each input")).toBeInTheDocument();
    expect(screen.getByText(/^Not verified/)).toBeInTheDocument();
    expect(container.textContent?.match(/VAT|who pays|carbon|tax paid|voucher|paid to households/gi)).toBeNull();
  });

  it("says when it starts from no carbon tax", async () => {
    const metadata = { ...effects.metadata, compared_with: "none" as const, current_law_rate: null };
    vi.mocked(getEffects).mockResolvedValue({ ...effects, metadata });
    render(page());
    expect(await screen.findByText(/Compared with no carbon tax, not with today's law: the carbon tax already in fuel prices/)).toBeInTheDocument();
    expect(screen.queryByText(/State budget/)).not.toBeInTheDocument();
  });

  it("shows the effect while the range is being computed, and says so under the first figure", async () => {
    let answer: (range: SensitivityResponse) => void = () => undefined;
    vi.mocked(getSensitivity).mockReturnValue(new Promise((resolve) => { answer = resolve; }));
    render(page());
    const card = await figure(TAX);
    expect(card).toHaveTextContent("€5.5 bnRange being computed…");
    expect(screen.getByText(/^Views of run-1/)).toBeInTheDocument();
    answer(sensitivity);
    await waitFor(() => { expect(card).toHaveTextContent("€5.5 bnfrom €4.6 bn to €5.5 bn"); });
  });

  it("sends to the limits of the population only when it has some, and warns beside losers that are not real", async () => {
    const { losers, ...others } = { ...effects.data, losers: effects.data.losers.map(() => 82_000), mean_loss: effects.data.losers.map(() => 44) };
    const reform = {
      data: { ...others, losers },
      metadata: { ...effects.metadata, policy_types: ["tax_benefit"], compared_with: "law_before" as const, unit: "tax_household" as const, current_law_rate: null },
    };
    vi.mocked(getEffects).mockResolvedValue(reform);
    const { unmount } = render(page());
    expect((await figure("Tax households that lose")).textContent).toBe("Tax households that lose82,000-€44 a year on average");
    expect(screen.queryByText(/read the limits of the population/)).not.toBeInTheDocument();
    expect(screen.getByText(/^Not verified/)).toBeInTheDocument();
    unmount();

    const official_cost = { amount: 2e9, gap: -0.05, source: "S1", losers: text("Not real losers.") };
    vi.mocked(getEffects).mockResolvedValue({ ...reform, metadata: { ...reform.metadata, official_cost } });
    render(page("run-1", true));
    expect(await figure("Tax households that lose")).toHaveTextContent(/on averageNot real losers\.$/);
    expect(screen.getByText(/read the limits of the population in step 2/)).toBeInTheDocument();
    // The costs of the range go from 1.7 to 2.1 bn
    expect(screen.getByText(/^Official costing: €2\.00 bn\. This result is 5% below it\. Source:/)).toBeInTheDocument();
  });

  it("says why there is no range, and keeps the effect", async () => {
    const why = "Population 'x' documents no alternative inputs";
    vi.mocked(getSensitivity).mockRejectedValue(
      new ApiError({ what: "No range", why, fix: "" }),
    );
    render(page());
    expect(await screen.findByText(new RegExp(`No uncertainty range: ${why}`))).toBeInTheDocument();
    expect(screen.getByText("€5.5 bn", { selector: "p" })).toBeInTheDocument();
    expect(screen.queryByText(/^from /)).not.toBeInTheDocument();
  });

  it("names the input that gives each end of the range", async () => {
    render(page());
    const row = (await screen.findByText("Tenth 1 (lowest incomes)", { selector: "td, th" })).closest("tr");
    expect(row).toHaveTextContent("Tenth 1 (lowest incomes)+€65: Energy use as declared+€80: Inputs unchanged");
  });

  it("does not present the revenue of a sample as national", async () => {
    vi.mocked(getEffects).mockResolvedValue({ ...effects, metadata: { ...effects.metadata, weighted: false } });
    render(page());
    expect(await screen.findByText("Tax paid by the households of the file, before VAT", { selector: "p" })).toBeInTheDocument();
  });

  it("warns only when the groups do not hold a tenth of the households each", async () => {
    const { unmount } = render(page()); // two groups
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
        ...nobody(11),
        revenue: groups.map(() => 8_000),
        spending: groups.map(() => null),
        budget: groups.map(() => 8_000),
      },
    });
    render(page());
    expect(await screen.findByText(/^Views of run-1/)).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("says how the tenths are sorted", async () => {
    const { unmount } = render(page());
    expect(await screen.findByText("Tenth 1 (lowest incomes)", { selector: "th" })).toBeInTheDocument();
    expect(screen.getByText(/this population does not give their consumption units/)).toBeInTheDocument();
    unmount();

    vi.mocked(getEffects).mockResolvedValue({ ...effects, metadata: { ...effects.metadata, tenths_by: "standard_of_living" } });
    render(page());
    expect(await screen.findByText("Tenth 1 (lowest standard of living)", { selector: "th" })).toBeInTheDocument();
    expect(screen.getByText(/income divided by the consumption units/)).toBeInTheDocument();
  });

  it("shows no figure when the run has none", async () => {
    vi.mocked(getEffects).mockRejectedValue(new ApiError({ why: "no household income", fix: "" }));
    render(page());
    await waitFor(() => { expect(screen.getByText(/not available: no household income/)).toBeInTheDocument(); });
    expect(screen.queryByText(/€/)).not.toBeInTheDocument();
  });
});
