// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Step 2: choose a population, look inside it, send one's own table or delete it. */

import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it } from "vitest";

import { say, type Written } from "@/language";
import { mockPopulation, mockPopulationDetail, text } from "../mock-library";
import { mockPopulationPreview } from "../mock-population-explorer";
import { answer, button, click, openApp, refused, simulated } from "../open-app";

const SHIPPED = mockPopulation({ checks_passed: 11, checks_total: 14, warnings: [text("The years are mixed.")] });
const UPLOADED = mockPopulation({ id: "mine", name: "mine.csv", origin: "uploaded" });
const BROKEN = mockPopulation({
  id: "broken", name: "broken.csv", origin: "uploaded", problem: { what: "It cannot be read", why: "The file is cut", fix: "Send it again" },
});
const card = async ({ name }: { name: Written }) => within(await screen.findByRole("article", { name: say(name) }));

beforeEach(async () => {
  answer({
    "GET /api/populations": { populations: [SHIPPED, UPLOADED, BROKEN] },
    "GET /api/populations/columns?unit=household": [],
    [`GET /api/populations/${SHIPPED.id}`]: mockPopulationDetail(),
    [`GET /api/populations/${SHIPPED.id}/preview`]: mockPopulationPreview,
  });
  await openApp("#population");
});

it("says of each population its size, its year, its checks and its warnings, and what can be done", async () => {
  const shipped = await card(SHIPPED);
  for (const text of ["Built-in", "11 of 14 checks pass", "100 rows for 5,000 households · 2019", "The years are mixed."]) {
    expect(shipped.getByText(text)).toBeInTheDocument();
  }
  const actions = async (one: typeof SHIPPED) => (await card(one)).getAllByRole("button").map((one) => one.textContent?.trim());
  expect(await actions(SHIPPED)).toEqual(["Choose", "Explore", "Sources and checks"]);
  expect(await actions(UPLOADED)).toEqual(["Choose", "Explore", ""]);
  expect((await card(BROKEN)).getByRole("button")).toHaveAccessibleName("Delete broken.csv");
  expect((await card(BROKEN)).getByRole("alert")).toHaveTextContent("The file is cut");
});

it("chooses one, and keeps it when it is clicked again", async () => {
  for (let click = 0; click < 2; click++) {
    await userEvent.click((await card(SHIPPED)).getByRole("button", { name: /^Cho/ }));
    expect((await card(SHIPPED)).getByRole("button", { name: "Chosen" })).toHaveAttribute("aria-pressed", "true");
    expect(simulated().population_id).toBe(SHIPPED.id);
  }
});

it("opens the rows or the sources of one, at its own address, without choosing it", async () => {
  await click("Sources and checks");
  expect(window.location.hash).toBe(`#population/${SHIPPED.id}`);
  expect(await screen.findByText("Survey of the tests")).toBeInTheDocument();
  await click("All populations");
  await userEvent.click((await card(SHIPPED)).getByRole("button", { name: "Explore" }));
  expect(await screen.findByRole("tab", { name: "Table" })).toHaveAttribute("aria-selected", "true");
  expect(simulated().population_id).toBe("");
});

it("uses the table just uploaded", async () => {
  answer({ "POST /api/populations/upload": UPLOADED });
  await click("Upload your own table");
  await userEvent.upload(screen.getByLabelText("Table of households"), new File(["a"], "mine.csv"));
  await click("Use it in the scenario");
  expect(simulated().population_id).toBe("mine");
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});

it("forgets a population once it is deleted, not when the server refuses", async () => {
  await userEvent.click((await card(UPLOADED)).getByRole("button", { name: "Choose" }));
  answer({ "DELETE /api/populations/mine": refused("The disk is full", 500) });
  await click("Delete mine.csv");
  await click("Delete");
  expect(await screen.findByText("Refused: The disk is full")).toBeInTheDocument();
  expect(simulated().population_id).toBe("mine");

  answer({ "DELETE /api/populations/mine": null, "GET /api/populations": { populations: [SHIPPED] } });
  await click("Delete mine.csv");
  await click("Delete");
  await waitFor(() => { expect(screen.queryByText("mine.csv")).not.toBeInTheDocument(); });
  expect(simulated().population_id).toBe("");
  expect(button(/^Next/)).toBeDisabled();
});
