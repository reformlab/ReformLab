// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * Step 2: make a population from published tables. The server answers what the real one did: see
 * tests/acceptance/test_screen_answers.py. What the screen writes is made by the real one in test_made_population.py.
 */

import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import type { PopulationDetail, PopulationInputs } from "@/api/types";
import { loadPopulation } from "@/utils/storage";
import recorded from "../fixtures/making-answers.json";
import { mockPopulation } from "../mock-library";
import { answer, button, click, openApp, refused, sentTo, simulated } from "../open-app";

const BUILD = "POST /api/populations/build";
const MADE = recorded[BUILD] as unknown as PopulationDetail;
const EXAMPLE = recorded["GET /api/populations/example"] as unknown as PopulationInputs;
const KEPT = { ...MADE, id: "my-region-1", name: "An invented region, 2024" };

/** The files of a request, with the description read. */
async function filesOf(body: unknown): Promise<{ description: Record<string, unknown>; tables: Record<string, string>; keep: FormDataEntryValue | null }> {
  const read = (file: File) => new Promise<string>((resolve) => {
    const reader = new FileReader();
    reader.onload = () => { resolve(reader.result as string); };
    reader.readAsText(file);
  });
  const files = (body as FormData).getAll("files") as File[];
  const [description, ...tables] = await Promise.all(files.map(read));
  return {
    description: JSON.parse(description) as Record<string, unknown>,
    tables: Object.fromEntries(tables.map((text, i) => [files[i + 1].name, text])),
    keep: (body as FormData).get("keep"),
  };
}
const lastBuilt = async () => filesOf(sentTo(BUILD).at(-1));
const part = (name: string | RegExp) => within(screen.getByRole("region", { name }));
/** Fill a box at once: one key at a time is slow. */
async function fill(label: string | RegExp, text: string, where: { getByLabelText: typeof screen.getByLabelText } = screen) {
  const box = where.getByLabelText(label);
  await userEvent.clear(box);
  if (text !== "") {
    await userEvent.click(box);
    await userEvent.paste(text);
  }
}
/** Paste a table in the window, and correct what the page proposes. */
async function addTable(text: string, correct?: (dialog: ReturnType<typeof within>) => Promise<void>) {
  await click("Add a table");
  const dialog = within(screen.getByRole("dialog"));
  await fill("Or paste the cells of a spreadsheet", text, dialog);
  await correct?.(dialog);
  await click("Add this table");
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"], now: new Date("2026-12-31T12:00:00Z") });
  answer({
    ...recorded,
    "GET /api/populations": { populations: [mockPopulation(), mockPopulation({ id: KEPT.id, name: KEPT.name, origin: "uploaded", can_be_changed: true })] },
    [`GET /api/populations/${KEPT.id}/inputs`]: EXAMPLE,
  });
});
afterEach(() => { vi.useRealTimers(); });

it("makes an example in one click, says how close it is, then puts it in the library and uses it", async () => {
  await openApp("#population");
  await click("Make a population");
  await click("Make the example");

  const result = within(await screen.findByRole("region", { name: "Result" }));
  expect(await result.findByText("10,000 rows for 1,800,000 households")).toBeInTheDocument();
  expect(result.getByText("38 of the 38 figures of the tables are given back within 2 points, or 2% for a mean.")).toBeInTheDocument();
  const [, aside] = MADE.closeness;
  expect(result.getByText(new RegExp(`^${String(aside.close)} of the 9 figures of the tables kept aside`))).toBeInTheDocument();
  expect((await lastBuilt()).keep).toBe("false");
  expect(simulated().population_id).toBe("");

  answer({ [BUILD]: KEPT });
  await click("Put it in the library and use it");
  expect(await screen.findByRole("heading", { name: "Choose a population" })).toBeInTheDocument();
  expect(await lastBuilt()).toMatchObject({ keep: "true", tables: EXAMPLE.tables });
  expect(simulated().population_id).toBe(KEPT.id);
  expect(loadPopulation()).toBeNull(); // nothing is left to go on with
});

it("compares each figure of a table with the households, and says which one is far", async () => {
  await openApp("#population/new");
  await click("Make the example");
  const summary = await screen.findByText(/^\d of 9 close$/);
  const table = summary.closest("details")!;
  await userEvent.click(summary);
  const rows = within(table).getAllByRole("row");
  const lines = MADE.tables.find(({ used }) => !used)!.lines;
  expect(rows).toHaveLength(lines.length + 1);
  expect(within(table).getAllByText(/\(far\)$/)).toHaveLength(9 - MADE.closeness[1].close);
});

it("says when the households are older than the numbers on the page, and makes them again", async () => {
  await openApp("#population/new");
  await click("Make the example");
  await screen.findByRole("button", { name: "Put it in the library and use it" });
  await fill("Petrol burnt by car", "650");
  expect(screen.queryByRole("button", { name: "Put it in the library and use it" })).not.toBeInTheDocument();
  expect(screen.getByText(/You have changed something since then/)).toBeInTheDocument();
  await click("Make them again");
  const { description } = await lastBuilt();
  expect(description.assumptions).toContainEqual(expect.objectContaining({ name: "petrol_by_car", value: 650, range: [600, 800] }));
});

it("makes a population from three tables pasted from a spreadsheet, an energy and a link", async () => {
  await openApp("#population/new");
  await click("Give my tables");
  expect(button("Make the households")).toBeDisabled();
  expect(part("Result").getAllByRole("listitem").map((one) => one.textContent)).toEqual([
    "the name of the population;", "the incomes: a table of households, or of their shares, by range of the income of the whole household;",
    "an energy: what the households burn, further down;", "the boxes marked in red.",
  ]);

  // One column for each type of home, a title, a note and totals: the page understands them
  const incomes = "Households by income and type of home\nYearly income\tFlat\tHouse\tTotal\nunder €15,000\t120,000\t60,000\t180,000\n€15,000 to €24,999\t150,000\t110,000\t260,000\n€25,000 to €39,999\t100,000\t170,000\t270,000\n€40,000 or more\t60,000\t230,000\t290,000\nTotal\t430,000\t570,000\t1,000,000\nSource: invented figures.";
  await addTable(incomes, async (dialog) => {
    expect(button("Add this table")).toBeDisabled(); // its source is missing
    await fill(/What these cases are/, "Type of home", dialog);
    await fill("Title of the publication", "Invented figures: homes in 2024", dialog);
    await fill("Address of its page", "https://example.org/homes", dialog);
    expect(dialog.getByText("Gives: Disposable income before the policy, by Type of home.")).toBeInTheDocument();
    expect(dialog.getByText("8 lines. 3 lines are left out: titles, notes or totals.")).toBeInTheDocument();
  });
  await addTable("Type of home;Surface;Share in %\nflat;under 40 m²;30.5\nflat;40 to 79 m²;49.5\nflat;80 m² or more;20\nhouse;under 40 m²;2\nhouse;40 to 79 m²;28\nhouse;80 m² or more;70");
  await addTable("Surface\tAverage gas (m³)\nunder 40 m²\t500\n40 to 79 m²\t900\n80 m² or more\t1,400");

  await fill("Name of the population", "My region, 2024");
  await userEvent.selectOptions(screen.getByLabelText("Add an energy"), "Petrol");
  await userEvent.selectOptions(screen.getByLabelText("How much: Petrol"), "So much for each");
  await fill("Petrol of each household", "600");
  await click("No source: an assumption.");
  await fill("Lowest, for the range: Petrol of each household", "500");
  await fill("Highest, for the range: Petrol of each household", "700");

  answer({ [BUILD]: { ...MADE, pairs: [{ columns: ["type_of_home", "surface"], known: "seen", strength: null }, { columns: ["income", "surface"], known: "apart", strength: null }] } });
  await click("Make the households");
  const links = part("4. What goes with what");
  expect(await links.findByText(/Type of home and Surface/)).toHaveTextContent("A table shows them together");
  await userEvent.selectOptions(links.getByLabelText("Link: Disposable income before the policy and Surface"), "go together a little");
  await click("Make them again");
  await waitFor(() => { expect(sentTo(BUILD)).toHaveLength(2); });

  // To write it again after a change: npx vitest run -u, with this file
  await expect(`${JSON.stringify(await lastBuilt(), null, 1)}\n`).toMatchFileSnapshot("../fixtures/making-sent.json");
});

it("lets the user say what a column is, in place of what the page proposed", async () => {
  await openApp("#population/new");
  await click("Make the example");
  await addTable("Income\tLitres\tHouseholds\nD1\t110\t20\nD2\t130\t40\nD3\t150\t60", async (dialog) => {
    expect(dialog.getByLabelText("What the column “Households” is")).toHaveValue("count");
    await userEvent.selectOptions(dialog.getByLabelText("What the column “Litres” is"), "Mean: Diesel, litres per year");
    expect(dialog.getByLabelText("What the column “Households” is")).toHaveValue("skip"); // one column gives the figures
    await userEvent.click(dialog.getByLabelText(/Keep it aside/));
    expect(dialog.getByText("Only checks: Diesel, by Income (3 equal groups).")).toBeInTheDocument();
  });
  expect(part("1. The tables").getByText(/^Only checks: Diesel/)).toBeInTheDocument();
});

it("does not take a table with a cell that is not a figure, and says which line", async () => {
  await openApp("#population/new");
  await click("Make the example");
  await click("Add a table");
  const dialog = within(screen.getByRole("dialog"));
  await fill(/Or paste/, "only one column", dialog);
  expect(dialog.getByRole("alert")).toHaveTextContent("This is not a table");
  await fill(/Or paste/, "Heating\tcount\ngas\t10\nwood\t20\noil\tsecret", dialog);
  expect(dialog.getByText("This line has no figure: oil, secret. Correct it or remove it above.")).toBeInTheDocument();
  expect(button("Add this table")).toBeDisabled();
});

it("shows a refusal at the top and next to the table that it names, until something changes", async () => {
  await openApp("#population/new");
  await click("Make the example");
  await screen.findByRole("button", { name: "Put it in the library and use it" });
  await click("Change heating.csv");
  await fill(/Or paste/, "tenure,heating,share\nowner,gas,40\nowner,oil,30", within(screen.getByRole("dialog")));
  await click("Keep the change");
  answer({ [BUILD]: refused("Line 2 of heating.csv does not add up to 100", 422) });
  await click("Make them again");
  const refusals = await screen.findAllByText(/Line 2 of heating.csv does not add up to 100/);
  expect(refusals).toHaveLength(2);
  expect(refusals[1].closest("li")).toHaveTextContent("Gives: Heating, by Owner or tenant. heating.csv");
  await click("Remove gas.csv");
  expect(screen.queryByText(/does not add up to 100/)).not.toBeInTheDocument();
});

it("opens a file, says what the page does not show of it, keeps it, and gives the file back", async () => {
  const steps = [...(EXAMPLE.description.steps as object[]), { mix: "region", of: { a: 1 }, counted: "persons" }];
  const rules = [{ name: "a rule" }];
  const save = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
  vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: () => "blob:x", revokeObjectURL: () => undefined }));
  answer({
    "POST /api/populations/read": { ...EXAMPLE, description: { ...EXAMPLE.description, steps, rules } },
    "POST /api/populations/archive": () => new Response("zip"),
  });
  await openApp("#population/new");
  const files = [new File(["id: x"], "description.yaml"), new File(["a,count"], "a.csv")];
  await userEvent.upload(screen.getByLabelText("Description and its tables"), files);
  expect(await screen.findByText("This population has some: mix, counted, rules.")).toBeInTheDocument();
  expect((sentTo("POST /api/populations/read")[0] as FormData).getAll("files")).toEqual(files);
  expect(sentTo(BUILD)).toEqual([]); // it is made when the user asks

  await fill("Name of the population", "Another name");
  await click("Download");
  await waitFor(() => { expect(save).toHaveBeenCalled(); });
  const { description, tables } = await filesOf(sentTo("POST /api/populations/archive")[0]);
  expect(description).toMatchObject({ title: "Another name", id: "another-name", steps, rules });
  expect(tables).toEqual(EXAMPLE.tables);
});

it("says why a file cannot be opened, and stays where it was", async () => {
  answer({ "POST /api/populations/read": refused("Two descriptions were sent", 422) });
  await openApp("#population/new");
  await userEvent.upload(screen.getByLabelText("Description and its tables"), new File(["id: x"], "description.yaml"));
  expect(await screen.findByRole("alert")).toHaveTextContent("Two descriptions were sent");
  expect(button("Make the example")).toBeEnabled();
});

it("opens a population of the library to change it, and only one that was made here", async () => {
  await openApp("#population");
  const cards = await screen.findAllByRole("article");
  expect(cards.map((card) => within(card).queryAllByRole("button", { name: "Change" }).length)).toEqual([0, 1]);
  expect(cards[1]).toHaveTextContent("Made from tables");
  await click("Change");
  expect(await screen.findByRole("button", { name: "Put it in the library and use it" })).toBeInTheDocument();
  expect(await lastBuilt()).toMatchObject({ keep: "false", tables: EXAMPLE.tables });
});

it("keeps in the browser what is being made, and asks before it is replaced", async () => {
  const page = await openApp("#population/new");
  await click("Give my tables");
  await fill("Name of the population", "Half done");
  page.unmount();

  await openApp(`#population/new/${KEPT.id}`);
  expect(await screen.findByText(/You were making “Half done” in this browser/)).toBeInTheDocument();
  expect(button("Open it")).toBeInTheDocument(); // not opened over the other one
  await click("Go on");
  expect(screen.getByLabelText("Name of the population")).toHaveValue("Half done");
});
