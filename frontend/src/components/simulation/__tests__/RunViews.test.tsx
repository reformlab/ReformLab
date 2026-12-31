// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The views of a run, on the answers recorded from the real server by `tests/acceptance/test_views.py`. */

import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import answers from "@/__tests__/fixtures/server-answers.json";
import recorded from "@/__tests__/fixtures/view-answers.json";
import type { AboutRun } from "@/api/types";
import { RunViews, type RunViewsProps } from "@/components/simulation/RunViews";
import { FIRST_CHOICE } from "@/components/simulation/views";
import { Safe } from "@/components/ui/safe";
import { setLanguage } from "@/language";

beforeEach(() => {
  setLanguage("en");
  vi.stubGlobal("fetch", vi.fn(async (address: string, options: RequestInit) => {
    const asked = JSON.stringify(JSON.parse(options.body as string));
    const found = recorded.find(({ request }) => JSON.stringify(request) === asked);
    if (address !== "/api/views" || !found) throw new Error(`The server was never asked ${asked}`);
    return Response.json(found.answer, { status: found.status });
  }));
});
afterEach(() => { vi.unstubAllGlobals(); });

const metadata = recorded[0].answer.metadata as AboutRun;
const RUN = { id: "run-1", label: "Tax", metadata };
const Shown = (props: Partial<RunViewsProps>) => <RunViews looking={useState(FIRST_CHOICE)} runs={[RUN]} years={[2026, 2027]} year={2026} {...props} />;
const show = (more: Partial<RunViewsProps> = {}) => render(<Shown {...more} />);
const choose = async (label: string, option: string) => { await userEvent.selectOptions(await screen.findByLabelText(label), option); };
const question = (name: string) => screen.findByRole("heading", { name });
/** The figures under the chart, line by line. */
async function figures() {
  const open = screen.queryByRole("button", { name: "Show the figures" });
  if (open) await userEvent.click(open);
  return screen.getAllByRole("row").slice(1).map((row) => [...row.children].map((cell) => cell.textContent));
}

it("answers each question with its chart and its figures", async () => {
  show();
  await question("Who gains and who loses, on average?");
  // Tenth, rows, households, income without the tax, effect
  expect(await figures()).toEqual([
    ["1", "1", "4", "€10,000", "+€200"], ["5", "1", "2", "€20,000", "€0"], ["7", "1", "1", "€30,000", "-€100"], ["8", "1", "3", "€40,000", "-€233"],
  ]);
  await choose("By", "Owner or tenant");
  await waitFor(async () => { expect((await figures()).map((row) => [row[0], row.at(-1)])).toEqual([["owner", "-€200"], ["tenant", "+€133"]]); });

  await choose("Look at", "Winners and losers");
  await question("How many gain, and how many lose?");
  expect(await figures()).toEqual([["owner", "2", "4", "4", "100%", "0%", "0%"], ["tenant", "2", "6", "0", "0%", "33%", "67%"]]);
  await choose("Look at", "Effect as a share of income");
  await question("Is the effect large next to their income?");
  expect((await figures()).map((row) => row.at(-1))).toEqual(["-0.53%", "+1.00%"]);

  await choose("Look at", "Spread");
  await question("Within a group, is the effect the same for all?");
  expect(await figures()).toEqual([
    ["owner", "2", "4", "-€233", "-€233", "-€233", "-€167", "-€100"], ["tenant", "2", "6", "€0", "€0", "+€200", "+€200", "+€200"],
  ]);
  await choose("Look at", "State budget");
  await question("What does the State receive, and what does it gain or lose?");
  // The amounts add up to the last one
  expect(await figures()).toEqual([["2026", "+€3,000", "-€3,000", "€0"], ["2027", "+€6,000", "-€6,000", "€0"]]);
});

/** The height of each bar, in pixels, whatever its colour. */
const heights = () => [...document.querySelectorAll(".recharts-bar-rectangle path")].map((bar) => Number(bar.getAttribute("height")));
const marks = () => [...document.querySelectorAll(".recharts-yAxis-tick-labels text")].map((mark) => mark.textContent);

it.each(["Effect in euros", "Effect as a share of income"])("draws no bar by year for a tax given back in full: %s", async (look) => {
  const { unmount } = show();
  await choose("By", "Year");
  await choose("Look at", look);
  await waitFor(async () => { expect((await figures()).map((row) => row.at(-1)?.replace(/[^\d.-]/g, ""))).toEqual(look === "Effect in euros" ? ["0", "0"] : ["0.00", "0.00"]); });
  expect(heights().every((height) => height === 0)).toBe(true);
  expect(marks().length).toBeGreaterThan(1);
  expect(new Set(marks()).size).toBe(marks().length); // the marks of the axis can be told apart
  unmount();

  show({ runs: [RUN, { ...RUN, id: "run-2", label: "Same tax, groups only" }] });
  await choose("By", "Year");
  await choose("Look at", look);
  await waitFor(async () => { expect(await figures()).toHaveLength(4); });
  expect(heights().every((height) => height === 0)).toBe(true);
});

it("shows what households own year after year, one chart for each thing", async () => {
  const about = answers["POST /api/indicators/effects"].metadata as AboutRun;
  vi.stubGlobal("fetch", vi.fn(async (_address: string, options: RequestInit) => {
    const asked = JSON.stringify({ ...JSON.parse(options.body as string) as object, run_id: undefined });
    return Response.json(answers[`POST /api/views ${asked}` as keyof typeof answers]);
  }));
  const run = { ...RUN, metadata: about };
  const { unmount } = show({ runs: [run] });
  await choose("Look at", "What households own");
  await question("Does what households own change over the years?");
  const charts = () => screen.getAllByRole("group").map((chart) => chart.textContent?.match(/^(Electric cars|Homes heated with (gas|oil))/)?.[0]);
  expect(charts()).toEqual(["Electric cars", "Homes heated with gas", "Homes heated with oil"]);
  const colours = within(screen.getByRole("list", { name: "What the colours stand for" })).getAllByRole("listitem");
  expect(colours.map((item) => item.textContent)).toEqual(["With today's law", "With the policies"]);
  // Out of how many cars or homes, then the share under the law, with the policies, and its range
  const [first, next, gas] = await figures();
  expect(first.slice(-5)).toEqual(["32.2 million", "2.81%", "2.81%", "2.81%", "2.93%"]);
  expect(next).toEqual(["Electric cars, among cars owned", "2027", "10", "29,478,400", "1.1 million", "+4,900", "32.2 million", "3.34%", "3.35%", "3.35%", "3.55%"]);
  expect(gas.slice(0, 2)).toEqual(["Homes heated with gas", "2026"]);
  await choose("By", "Tenth of households");
  await question("What do households own?");
  await waitFor(async () => { expect(await figures()).toHaveLength(30); });
  expect(screen.getByText(/the range is only known for all households/)).toBeInTheDocument();
  await choose("Look at", "Effect in euros"); // the tenths stay: the reader chose them
  expect(screen.getByLabelText("By")).toHaveValue("decile");
  unmount();

  show({ runs: [run, { ...run, id: "run-2", label: "Another tax" }] });
  await choose("Look at", "What households own");
  await waitFor(async () => { expect(await figures()).toHaveLength(12); });
  expect(charts()).toHaveLength(3);
  expect(within(screen.getByRole("list", { name: "What the colours stand for" })).getAllByRole("listitem").map((item) => item.textContent)).toEqual(["Tax", "Another tax"]);
});

it("names the three cases even when all households are in the same one", async () => {
  show();
  await choose("By", "Owner or tenant");
  await choose("Look at", "Winners and losers");
  await question("How many gain, and how many lose?");
  const colours = within(screen.getByRole("list", { name: "What the colours stand for" })).getAllByRole("listitem");
  expect(colours.map((item) => item.textContent)).toEqual(["Income falls", "Income stays the same", "Income rises"]);
});

it("reads the same result by year, and by two groups at once", async () => {
  show();
  await choose("By", "Year");
  await question("Does the average effect change over the years?");
  await choose("By", "Owner or tenant");
  await choose("then by", "Year");
  await waitFor(async () => { expect(await figures()).toHaveLength(4); });
  expect((await figures()).map((row) => [row[0], row[1], row.at(-1)])).toEqual([
    ["owner", "2026", "-€200"], ["owner", "2027", "-€400"], ["tenant", "2026", "+€133"], ["tenant", "2027", "+€267"],
  ]);
});

it("counts households by amount, and draws one point per row", async () => {
  show();
  await choose("Look at", "Number by amount");
  await question("How many gain or lose each amount?");
  const amounts = (await figures()).filter((row) => row[1] !== "0");
  expect(amounts.map(([amount, households, share]) => [amount, households, share])).toEqual([
    ["Loss of €200 or more", "3", "30.0%"], ["Loss of €100 to less than €150", "1", "10.0%"], ["No change", "2", "20.0%"], ["Gain of €200 or more", "4", "40.0%"],
  ]);
  await choose("Look at", "One point per row");
  await choose("Colours by", "Owner or tenant");
  await waitFor(() => { expect(screen.getByRole("list", { name: "What the colours stand for" })).toHaveTextContent("ownertenant"); });
  expect(document.querySelectorAll(".recharts-scatter-symbol")).toHaveLength(4);
});

it("puts the range of each year next to its amount, and says when a group has none", async () => {
  const rangeOf = (_: string, column: string, year: number): [number, number] | null => (column === "budget" ? null : [year - 2000, 2 * (year - 2000)]);
  show({ rangeOf });
  await question("Who gains and who loses, on average?");
  expect((await figures())[0]).toEqual(["1", "1", "4", "€10,000", "+€200", "+€26", "+€52"]);
  expect(screen.getByText(/The black line is the range/)).toBeInTheDocument();
  await choose("By", "Owner or tenant");
  expect(await screen.findByText(/There is no range by group/)).toBeInTheDocument();
  expect(screen.queryByText(/The black line/)).not.toBeInTheDocument();
  await choose("Look at", "State budget");
  await question("What does the State receive, and what does it gain or lose?");
  expect(await figures()).toEqual([
    ["2026", "+€3,000", "+€26", "+€52", "-€3,000", "-€52", "-€26", "€0"],
    ["2027", "+€6,000", "+€27", "+€54", "-€6,000", "-€54", "-€27", "€0"],
  ]);
});

it("says why a view is not possible and what to do, and still shows the others", async () => {
  setLanguage("fr");
  show({ runs: [{ ...RUN, id: "run-2" }] });
  await choose("Regarder", "Dispersion");
  const why = await screen.findByRole("alert");
  expect(why).toHaveTextContent("La dispersion dans un groupe demande le détail de chaque ménage");
  expect(why).toHaveTextContent("Relancez la simulation en conservant chaque ménage");
  await choose("Regarder", "Budget de l'État");
  await question("Que reçoit l'État, et que gagne-t-il ou perd-il\u00a0?");
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
});

it("puts two runs on the same chart, or one next to the other when the colours are taken", async () => {
  show({ runs: [RUN, { ...RUN, id: "run-2", label: "Same tax, groups only" }] });
  await question("Who gains and who loses, on average?");
  const colours = screen.getByRole("list", { name: "What the colours stand for" });
  expect(within(colours).getAllByRole("listitem").map((item) => item.textContent)).toEqual(["Tax", "Same tax, groups only"]);
  expect((await figures()).filter(([tenth]) => tenth === "1").map((row) => [row[1], row.at(-1)])).toEqual([["Tax", "+€200"], ["Same tax, groups only", "+€200"]]);
  // A view that one of them cannot give says which one
  await choose("Look at", "Spread");
  expect((await screen.findByRole("alert")).previousElementSibling).toHaveTextContent("Same tax, groups only");
  await choose("Look at", "State budget");
  expect(await screen.findAllByRole("group", { name: /What does the State receive.*(Tax|only)$/ })).toHaveLength(2);
});

it("counts two runs in the same bands of amounts, face to face", async () => {
  show({ runs: [RUN, { ...RUN, id: "run-3", label: "Nothing given back" }] });
  await choose("Look at", "Number by amount");
  await waitFor(async () => { expect(new Set((await figures()).map(([run]) => run))).toEqual(new Set(["Tax", "Nothing given back"])); });
  const rows = await figures();
  const bandsOf = (label: string) => rows.filter(([run]) => run === label).map(([, amount]) => amount);
  expect(bandsOf("Tax")).toEqual(bandsOf("Nothing given back"));
  // From the band where someone is in one run, to the band where someone is in the other
  expect([bandsOf("Tax")[0], bandsOf("Tax").at(-1)]).toEqual(["Loss of €500 or more", "Gain of €200 or more"]);
});

/** Answer with these lines, whatever is asked. */
const answerWith = (data: Record<string, unknown[]>, more: Record<string, unknown>) => {
  vi.stubGlobal("fetch", vi.fn(async () => Response.json({ data, metadata: { ...metadata, ...more }, warnings: [] })));
};
const MEANS = { rows: [300, 12], households: [5, 5], mean_income: [1, 1], mean_effect: [10, -400], share_of_income: [1, -4], losers: [0, 100], unchanged: [0, 0], winners: [100, 0] };

it("says how many groups rest on few rows, and on what the effect depends more than on the tenth", async () => {
  answerWith({ decile: [1, 2], ...MEANS }, { few_rows: 20, depends_more_on: { column: "tenure", lowest: -300, highest: 45 } });
  const { unmount } = show();
  expect(await screen.findByText(/Groups of fewer than 20 rows of the population: 1 of 2\. A row is one household/)).toBeInTheDocument();
  expect((await figures()).map((row) => row[1])).toEqual(["300", "12"]);
  expect(screen.getByText(/varies more with "Owner or tenant" than with the tenth: from -€300 to \+€45 on average/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Show it" }));
  expect(screen.getByLabelText("By")).toHaveValue("tenure");
  unmount();

  // Two rows that are the averages of millions of households are not few
  answerWith({ decile: [1, 2], ...MEANS }, { few_rows: 20, averages: true });
  show();
  await screen.findByRole("button", { name: "CSV" });
  expect(screen.queryByText(/fewer than 20 rows/)).not.toBeInTheDocument();
});

it("writes the cents of amounts of less than one euro", async () => {
  answerWith({ band: [1, 2, 3], from: [null, -0.1, 0], to: [-0.1, 0, 0], households: [1, 1, 1], share: [30, 30, 40] }, { bands: [-0.1, 0, 0.1] });
  show();
  await choose("Look at", "Number by amount");
  await waitFor(async () => { expect((await figures()).map(([amount]) => amount)).toEqual(["Loss of €0.10 or more", "Loss of less than €0.10", "No change"]); });
});

it("sorts and shades many numbers as numbers, though the server sends them as text", async () => {
  const names = { group_columns: [{ name: "persons", meaning: null, labels: {} }] };
  answerWith({ persons: ["11", "4", "other values"], from: [0, 0, 0], to: [null, null, null], band: [1, 1, 1], households: [1, 1, 1], share: [30, 30, 40] }, { ...names, colours: [6, 4, 11, 8] });
  show({ runs: [{ ...RUN, metadata: { ...metadata, ...names } }] });
  await choose("Look at", "Number by amount");
  await choose("Colours by", "persons");
  const colours = await screen.findByRole("list", { name: "What the colours stand for" });
  expect([...colours.querySelectorAll("li")].map((item) => [item.textContent, item.querySelector<HTMLElement>("[data-swatch]")!.style.backgroundColor])).toEqual([
    ["4", "var(--chart-first)"], ["11", "var(--chart-last)"], ["Other values", "var(--chart-others)"],
  ]);
});

it("keeps the chart in hand until the next answer, from one column to another", async () => {
  const both = { ...metadata, group_columns: [...metadata.group_columns, { name: "zone", meaning: null, labels: {} }] };
  const ofTenure = recorded.find(({ request }) => request.by.join() === "tenure" && request.view === "means")!.answer;
  let answer: (response: Response) => void = () => undefined;
  const played = fetch;
  vi.stubGlobal("fetch", vi.fn((address: string, options: RequestInit) =>
    ((options.body as string).includes("zone") ? new Promise<Response>((resolve) => { answer = resolve; }) : played(address, options))));
  show({ runs: [{ ...RUN, metadata: both }] });
  await choose("By", "Owner or tenant");
  await waitFor(async () => { expect((await figures()).map(([name]) => name)).toEqual(["owner", "tenant"]); });

  await choose("By", "zone");
  expect((await figures()).map(([name]) => name)).toEqual(["owner", "tenant"]);
  const data: Record<string, unknown> = { ...ofTenure.data, zone: ["north", "south"] };
  delete data.tenure;
  answer(Response.json({ data, metadata: both, warnings: [] }));
  await waitFor(async () => { expect((await figures()).map((row) => [row[0], row.at(-1)])).toEqual([["north", "-€200"], ["south", "+€133"]]); });
});

it("keeps the page when a chart cannot be drawn, and draws the next one", async () => {
  vi.spyOn(console, "error").mockImplementation(() => undefined);
  const played = fetch;
  // An answer without its table
  vi.stubGlobal("fetch", vi.fn(async (address: string, options: RequestInit) =>
    ((options.body as string).includes("spread") ? Response.json({ data: null, metadata, warnings: [] }) : played(address, options))));
  show();
  await choose("Look at", "Spread");
  expect(await screen.findByRole("alert")).toHaveTextContent(/^This chart could not be drawn/);
  await choose("Look at", "State budget");
  await question("What does the State receive, and what does it gain or lose?");
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
});

it("tries a chart again when it is given something else, with the same choice", async () => {
  vi.spyOn(console, "error").mockImplementation(() => undefined);
  let broken = true;
  const Part = () => { if (broken) throw new Error("no figures"); return <p>drawn</p>; };
  const { rerender } = render(<Safe chart><Part /></Safe>);
  expect(screen.getByRole("alert")).toHaveTextContent(/^This chart could not be drawn/);
  rerender(<Safe chart><Part /></Safe>);
  expect(screen.getByRole("alert")).toBeInTheDocument();
  broken = false;
  rerender(<Safe chart><Part /></Safe>);
  expect(screen.getByText("drawn")).toBeInTheDocument();
});

it("what new choices change in a law that no policy replaces has its own bar, and a sentence", async () => {
  const law = [
    { column: "moved_carbon_tax", name: { en: "Effect of new choices: the carbon tax", fr: "" }, tax: true },
    { column: "moved_purchase_aid", name: { en: "Effect of new choices: the aid in force", fr: "" }, tax: false },
  ];
  const payments = [{ column: "paid_energy_voucher", name: { en: "Cost of the vouchers", fr: "" } }];
  const data = { year: [2026], received: [0], paid_energy_voucher: [-3e9], moved_carbon_tax: [-2e9], moved_purchase_aid: [0], change: [-5e9] };
  vi.stubGlobal("fetch", vi.fn(async () => Response.json({ data, metadata: { ...metadata, payments, law, by: [] }, warnings: [] })));
  show();
  await choose("Look at", "State budget");
  // No tax was asked for, and no aid changes: neither has a bar
  await waitFor(async () => { expect(await figures()).toEqual([["2026", "-€3.0 bn", "-€2.0 bn", "-€5.0 bn"]]); });
  expect(screen.getByText(/“Effect of new choices” is what changes in a law/)).toBeInTheDocument();
});
