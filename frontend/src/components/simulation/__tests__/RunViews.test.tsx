// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The views of a run, on the answers recorded from the real server by `tests/acceptance/test_views.py`. */

import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import recorded from "@/__tests__/fixtures/view-answers.json";
import { RunViews } from "@/components/simulation/RunViews";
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

const RUN = [{ id: "run-1", label: "Tax" }];
const choose = async (label: string, option: string) => { await userEvent.selectOptions(await screen.findByLabelText(label), option); };
const question = (name: string) => screen.findByRole("heading", { name });
/** The figures under the chart, line by line. */
async function figures() {
  const open = screen.queryByRole("button", { name: "Show the figures" });
  if (open) await userEvent.click(open);
  return screen.getAllByRole("row").slice(1).map((row) => [...row.children].map((cell) => cell.textContent));
}

it("answers each question with its chart and its figures", async () => {
  render(<RunViews runs={RUN} year={2026} />);
  await question("Who gains and who loses, on average?");
  // Tenth, households, income without the tax, effect
  expect(await figures()).toEqual([
    ["1", "4", "€10,000", "+€200"], ["5", "2", "€20,000", "€0"], ["7", "1", "€30,000", "-€100"], ["8", "3", "€40,000", "-€233"],
  ]);
  await choose("By", "Owner or tenant");
  await waitFor(async () => { expect((await figures()).map(([name, , , effect]) => [name, effect])).toEqual([["owner", "-€200"], ["tenant", "+€133"]]); });

  await choose("Look at", "Winners and losers");
  await question("How many gain, and how many lose?");
  expect(await figures()).toEqual([["owner", "4", "100%", "0%", "0%"], ["tenant", "6", "0%", "33%", "67%"]]);
  await choose("Look at", "Effect as a share of income");
  await question("Is the effect large next to their income?");
  expect((await figures()).map((row) => row.at(-1))).toEqual(["-0.53%", "+1.00%"]);

  await choose("Look at", "Spread within a group");
  await question("Within a group, is the effect the same for all?");
  expect(await figures()).toEqual([
    ["owner", "4", "-€233", "-€233", "-€233", "-€167", "-€100"], ["tenant", "6", "€0", "€0", "+€200", "+€200", "+€200"],
  ]);
  await choose("Look at", "State budget");
  await question("What does the State receive, and what does it gain or lose?");
  expect(await figures()).toEqual([["2026", "€3,000", "€3,000", "€0"], ["2027", "€6,000", "€6,000", "€0"]]);
});

it("reads the same result by year, and by two groups at once", async () => {
  render(<RunViews runs={RUN} year={2026} />);
  await choose("By", "Year");
  await question("Does the average effect change over the years?");
  await choose("By", "Owner or tenant");
  await choose("then by", "Year");
  await waitFor(async () => { expect(await figures()).toHaveLength(4); });
  expect((await figures()).map(([tenure, year, , , effect]) => [tenure, year, effect])).toEqual([
    ["owner", "2026", "-€200"], ["owner", "2027", "-€400"], ["tenant", "2026", "+€133"], ["tenant", "2027", "+€267"],
  ]);
});

it("counts households by amount, and draws one point per row", async () => {
  render(<RunViews runs={RUN} year={2026} />);
  await choose("Look at", "Number by amount");
  await question("How many gain or lose each amount?");
  const amounts = (await figures()).filter((row) => row[1] !== "0");
  expect(amounts.map(([amount, households, share]) => [amount, households, share])).toEqual([
    ["Loss of more than €200", "3", "30.0%"], ["Loss of €50 to €100", "1", "10.0%"], ["No change", "2", "20.0%"], ["Gain of €150 to €200", "4", "40.0%"],
  ]);
  await choose("Look at", "One point per row");
  await choose("Colours by", "Owner or tenant");
  await waitFor(() => { expect(screen.getByRole("list", { name: "What the colours stand for" })).toHaveTextContent("ownertenant"); });
  expect(document.querySelectorAll(".recharts-scatter-symbol")).toHaveLength(4);
});

it("puts the range of each year next to its amount", async () => {
  const rangeOf = (_: string, column: string, year: number): [number, number] | null => (column === "revenue" ? [year, 2 * year] : null);
  render(<RunViews runs={RUN} year={2026} rangeOf={rangeOf} />);
  await choose("Look at", "State budget");
  await question("What does the State receive, and what does it gain or lose?");
  expect(await figures()).toEqual([
    ["2026", "€3,000", "€2,026", "€4,052", "€3,000", "€0"], ["2027", "€6,000", "€2,027", "€4,054", "€6,000", "€0"],
  ]);
});

it("says why a view is not possible and what to do, and still shows the others", async () => {
  setLanguage("fr");
  render(<RunViews runs={[{ id: "run-2", label: "" }]} year={2026} />);
  await choose("Regarder", "Dispersion dans un groupe");
  const why = await screen.findByRole("alert");
  expect(why).toHaveTextContent("La dispersion dans un groupe demande le détail de chaque ménage");
  expect(why).toHaveTextContent("Relancez la simulation en conservant chaque ménage");
  await choose("Regarder", "Budget de l'État");
  await question("Que reçoit l'État, et que gagne-t-il ou perd-il\u00a0?");
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
});

it("puts two runs on the same chart, or one next to the other when the colours are taken", async () => {
  render(<RunViews runs={[...RUN, { id: "run-2", label: "Same tax, groups only" }]} year={2026} />);
  await question("Who gains and who loses, on average?");
  const colours = screen.getByRole("list", { name: "What the colours stand for" });
  expect(within(colours).getAllByRole("listitem").map((item) => item.textContent)).toEqual(["Tax", "Same tax, groups only"]);
  expect((await figures()).filter(([tenth]) => tenth === "1").map((row) => [row[1], row.at(-1)])).toEqual([["Tax", "+€200"], ["Same tax, groups only", "+€200"]]);
  await choose("Look at", "State budget");
  expect(await screen.findAllByRole("group", { name: /What does the State receive.*(Tax|only)$/ })).toHaveLength(2);
});
