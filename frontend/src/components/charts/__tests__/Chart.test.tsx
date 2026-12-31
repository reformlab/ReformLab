// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";

import { Chart } from "@/components/charts/Chart";
import { widthOf } from "@/components/charts/layout";
import { type Column, type Line, partsOf, scaleOf } from "@/components/charts/table";
import { saveCsv } from "@/utils/save-file";

vi.mock("@/utils/save-file", async (original) => ({ ...(await original<object>()), saveCsv: vi.fn() }));
afterEach(() => { vi.restoreAllMocks(); });

const percent = (value: unknown) => `${Math.round(Number(value) * 100)}%`;
const column = (key: string, name: string, text: Column["text"] = String): Column => ({ key, name, text });

/** What households choose, as the server will send it: one line per group and option. */
const DECISIONS: Line[] = [
  { group: "owners", option: "heat pump", before: 0.2, after: 0.5, weight: 100 },
  { group: "owners", option: "gas boiler", before: 0.8, after: 0.5, weight: 100 },
  { group: "tenants", option: "heat pump", before: 0.1, after: 0.25, weight: 50 },
  { group: "tenants", option: "gas boiler", before: 0.9, after: 0.75, weight: 50 },
];
const option = partsOf(column("option", "Option"), DECISIONS);
const before = { ...column("before", "Before", percent), pale: true };
const after = column("after", "After", percent);

const drawn = (chart: HTMLElement) => [...chart.querySelectorAll("svg text")].map((text) => text.textContent);

it("draws two bars per group, each made of the options, and says what colours and shades are", () => {
  render(<Chart title="What do they choose?" lines={DECISIONS} file="choice" drawing={{ form: "bars", by: column("group", "Group"), values: [before, after], parts: option, stacked: "parts" }} />);
  const chart = screen.getByRole("group", { name: "What do they choose?" });
  expect(chart.querySelectorAll(".recharts-bar")).toHaveLength(4);
  expect(chart.querySelectorAll(".recharts-bar-rectangle")).toHaveLength(8);
  expect(drawn(chart)).toEqual(expect.arrayContaining(["owners", "tenants", "20%", "80%", "50%", "25%", "75%"]));
  const colours = within(screen.getByRole("list", { name: "What the colours stand for" })).getAllByRole("listitem");
  expect(colours.map((item) => item.textContent)).toEqual(["heat pump", "gas boiler", "Before", "After"]);
});

it("keeps room for the total at the end of the longest bar", () => {
  const share = (value: unknown) => `${Number(value)} %`;
  const lines = [{ band: "loss", part: "a", share: 40 }, { band: "loss", part: "b", share: 21.5 }, { band: "gain", part: "a", share: 38.5 }];
  render(<Chart title="How many?" lines={lines} file="many" drawing={{ form: "bars", lying: true, stacked: "parts", by: column("band", "Band"), values: [column("share", "Share", share)], parts: partsOf(column("part", "Part"), lines) }} />);
  const svg = document.querySelector("svg.recharts-surface")!;
  const total = [...svg.querySelectorAll("text")].find((text) => text.textContent === "61.5 %")!;
  expect(Number(total.getAttribute("x")) + widthOf("61.5 %")).toBeLessThanOrEqual(Number(svg.getAttribute("width")));
});

it("draws a point per line, next to the line where both chances are equal", () => {
  render(<Chart title="Who changes?" lines={DECISIONS} file="change" drawing={{ form: "points", x: before, y: after, size: column("weight", "Households"), parts: option, equal: true }} />);
  const chart = screen.getByRole("group", { name: "Who changes?" });
  expect(chart.querySelectorAll(".recharts-scatter-symbol")).toHaveLength(4);
  expect(chart.querySelectorAll(".recharts-reference-line-line")).toHaveLength(2);
});

it("shows the same figures in a table, and gives the table of the server as a file", async () => {
  render(<Chart title="What do they choose?" lines={DECISIONS} file="choice" more={[column("weight", "Households")]} drawing={{ form: "bars", by: column("group", "Group"), values: [before, after], parts: option }} />);
  expect(screen.queryByRole("table")).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Show the figures" }));
  const rows = screen.getAllByRole("row").map((row) => [...row.children].map((cell) => cell.textContent));
  expect(rows[0]).toEqual(["Group", "Option", "Households", "Before", "After"]);
  expect(rows[1]).toEqual(["owners", "heat pump", "100", "20%", "50%"]);
  expect(rows).toHaveLength(5);

  await userEvent.click(screen.getByRole("button", { name: "CSV" }));
  expect(saveCsv).toHaveBeenCalledWith(DECISIONS, "choice");
});

it("puts bars one under the other when the names do not fit, as on a phone, with every figure", () => {
  vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(320);
  const lines = ["single person", "couple without children", "couple with children"].map((group, i) => ({ group, amount: 100 * i - 100 }));
  render(<Chart title="Who gains?" lines={lines} file="gain" drawing={{ form: "bars", by: column("group", "Group"), values: [column("amount", "Amount", (value) => `${Number(value)} €`)] }} />);
  const chart = screen.getByRole("group", { name: "Who gains?" });
  // A name too long for its column takes two lines
  expect([...chart.querySelectorAll("svg tspan")].map((line) => line.textContent)).toEqual(expect.arrayContaining(["single person", "couple without", "children"]));
  // The marks of the axis, then the figure of each bar
  expect(drawn(chart).filter((text) => text?.endsWith("€"))).toEqual(["-100 €", "0 €", "100 €", "-100 €", "0 €", "100 €"]);
});

it("writes a long name whole, on as many lines as it needs, with a row high enough for them", () => {
  vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(320);
  const lines = ["couple neither married nor with a PACS", "one parent"].map((group) => ({ group, amount: 100 }));
  render(<Chart title="Who gains?" lines={lines} file="gain" drawing={{ form: "bars", by: column("group", "Group"), values: [column("amount", "Amount")] }} />);
  const [long, short] = [...screen.getByRole("group", { name: "Who gains?" }).querySelectorAll("svg text")].filter((text) => /^(couple|one)/.test(text.textContent ?? ""));
  const words = [...long.querySelectorAll("tspan")].map((line) => line.textContent);
  expect(words.join(" ")).toBe("couple neither married nor with a PACS");
  expect(words.length).toBeGreaterThan(2);
  expect(Number(short.getAttribute("y")) - Number(long.getAttribute("y"))).toBeGreaterThanOrEqual(13 * words.length);
});

it("keeps zero on the axis, with round amounts", () => {
  expect(scaleOf([12, 73, -39], String)).toEqual({ domain: [-39, 73], ticks: [0, 50] });
  expect(scaleOf([0.3, 0.9], String).ticks).toEqual([0, 0.2, 0.4, 0.6, 0.8].map((tick) => expect.closeTo(tick)));
  expect(scaleOf([-5, -2], String).domain).toEqual([-5, 0]);
  expect(scaleOf([1990, 2020], String, 5, true).domain).toEqual([1990, 2020]);
  // Zero alone would give no measure
  expect(scaleOf([-150, 260], String, 1).ticks).toEqual([0, 200]);
});

it("does not stretch the axis to amounts that would all be written zero", () => {
  const euros = (value: number) => `${Math.round(value)} €`;
  // What a computer leaves of a tax given back in full
  for (const rest of [[2e-11, 1e-11], [-2e-11], [0], [0.3]]) {
    const { domain: [low, high], ticks } = scaleOf(rest, euros);
    expect(high - low).toBe(5);
    expect(new Set(ticks.map(euros)).size).toBe(ticks.length);
  }
});

it("keeps the colour of each value when another is not in the chart, and shades numbers in their order", () => {
  const place = column("place", "Place");
  const lines = (...places: Line[string][]) => places.map((value) => ({ place: value }));
  const [north, south] = partsOf(place, lines("north", "south")).values;
  expect(partsOf(place, lines("south"), ["north", "south"]).values).toEqual([south]);
  expect(partsOf(place, lines("other", "north"), ["north", "south"]).values.map(({ value, color }) => [value, color.fill])).toEqual([
    ["north", north.color.fill], ["other", "var(--chart-others)"],
  ]);
  const persons = partsOf(place, lines(11, 4, 8, "other"), [4, 6, 8, 11]).values;
  expect(persons.map(({ value }) => value)).toEqual([4, 8, 11, "other"]);
  expect(persons[2].color.fill).toBe("var(--chart-last)");
});

it("goes from lying bars to upright ones without a place that is not a number", () => {
  const said = vi.spyOn(console, "error");
  const bars = (lying: boolean) => <Chart title="Turn" file="turn" lines={[{ group: "a", amount: 3 }, { group: "b", amount: -2 }]} drawing={{ form: "bars", lying, by: column("group", "Group"), values: [column("amount", "Amount")] }} />;
  const { rerender } = render(bars(true));
  rerender(bars(false));
  rerender(bars(true));
  expect(said).not.toHaveBeenCalled();
});

it("draws no range whose ends are written alike: it would be read as a minus sign", () => {
  const euros = (value: unknown) => `${Math.round(Number(value))} €`;
  const lines = [{ group: "a", amount: 0, low: -0.2, high: 0.1 }, { group: "b", amount: 50, low: 40, high: 80 }];
  render(<Chart title="Who gains?" lines={lines} file="gain" drawing={{ form: "bars", by: column("group", "Group"), values: [{ ...column("amount", "Amount", euros), range: [column("low", "Lowest", euros), column("high", "Highest", euros)] }] }} />);
  expect(document.querySelectorAll("path[data-range]")).toHaveLength(1);
});

it("writes the figure at the end of the bar, and draws its range beside it", () => {
  const euros = (value: unknown) => `${Number(value)} €`;
  const lines = [{ group: "a", amount: -24, low: -70, high: -5 }, { group: "b", amount: 50, low: 40, high: 80 }];
  render(<Chart title="Who gains?" lines={lines} file="gain" drawing={{ form: "bars", by: column("group", "Group"), values: [{ ...column("amount", "Amount", euros), range: [column("low", "Lowest", euros), column("high", "Highest", euros)] }] }} />);
  const chart = screen.getByRole("group", { name: "Who gains?" });
  const placeOf = (text: string) => Number([...chart.querySelectorAll("text")].filter((one) => one.textContent === text).at(-1)?.getAttribute("y"));
  // One pixel of the axis, from the figures of the axis: -50 and 0
  const pixels = (placeOf("-50 €") - placeOf("0 €")) / 50;
  const end = (amount: number) => placeOf("0 €") - amount * pixels;
  expect(placeOf("-24 €")).toBeCloseTo(end(-24) + 5, 0);
  const range = chart.querySelector("path[data-range]")!.getAttribute("d")!.match(/[\d.]+/g)!.map(Number);
  expect([range[1], range[3]]).toEqual([end(-70), end(-5)].map((place) => expect.closeTo(place, 0)));
});
