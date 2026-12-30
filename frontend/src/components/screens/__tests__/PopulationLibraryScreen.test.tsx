// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What each card of the library says, and what can be done with it. */

import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { mockPopulation } from "@/__tests__/mock-library";
import { PopulationLibraryScreen, type PopulationLibraryScreenProps } from "@/components/screens/PopulationLibraryScreen";

const SHIPPED = mockPopulation({ checks_passed: 12, checks_total: 14, warnings: ["The years are mixed."] });
const UPLOADED = mockPopulation({ id: "mine", name: "mine.csv", origin: "uploaded", description: "", years: [], rows: 1, households: 40 });
const BROKEN = mockPopulation({
  id: "broken",
  name: "broken",
  origin: "uploaded",
  rows: null,
  households: null,
  problem: { what: "broken cannot be used", why: "Its file is missing", fix: "Delete it and send the file again" },
});

function renderLibrary(props: Partial<PopulationLibraryScreenProps> = {}) {
  const actions = {
    onPreview: vi.fn(), onExplore: vi.fn(), onRecipe: vi.fn(), onSelect: vi.fn(), onDelete: vi.fn(), onUpload: vi.fn(),
  };
  const { container } = render(
    <PopulationLibraryScreen
      populations={[SHIPPED, UPLOADED, BROKEN]}
      selectedPopulationId=""
      loading={false}
      {...actions}
      {...props}
    />,
  );
  return { ...actions, container };
}

const card = (name: string) => within(screen.getByRole("article", { name }));

describe("PopulationLibraryScreen", () => {
  it("says of each population its size, its years, its checks and its warnings", () => {
    renderLibrary();
    const shipped = card(SHIPPED.name);
    expect(shipped.getByText("Built-in")).toBeInTheDocument();
    expect(shipped.getByText("100 rows for 5,000 households · 2019")).toBeInTheDocument();
    expect(shipped.getByText("12 of 14 checks pass")).toBeInTheDocument();
    expect(shipped.getByText("The years are mixed.")).toBeInTheDocument();

    const uploaded = card("mine.csv");
    expect(uploaded.getByText("Uploaded")).toBeInTheDocument();
    expect(uploaded.getByText("1 row for 40 households")).toBeInTheDocument();
    expect(uploaded.queryByText(/checks pass/)).not.toBeInTheDocument();
  });

  it("calls the action of each button with the population", async () => {
    const { onPreview, onExplore, onRecipe, onSelect } = renderLibrary();
    const user = userEvent.setup();
    const shipped = card(SHIPPED.name);
    for (const [name, action] of [
      ["Preview", onPreview], ["Explore", onExplore], ["Sources and checks", onRecipe], ["Select", onSelect],
    ] as const) {
      await user.click(shipped.getByRole("button", { name }));
      expect(action).toHaveBeenCalledWith(SHIPPED.id);
    }
  });

  it("lets the user delete only what was uploaded", async () => {
    const { onDelete } = renderLibrary();
    expect(card(SHIPPED.name).queryByRole("button", { name: "Delete" })).not.toBeInTheDocument();
    await userEvent.setup().click(card("mine.csv").getByRole("button", { name: "Delete" }));
    expect(onDelete).toHaveBeenCalledWith("mine");
  });

  it("shows why a population cannot be used, and only lets the user delete it", () => {
    renderLibrary();
    const broken = card("broken");
    expect(broken.getByRole("alert")).toHaveTextContent("Its file is missing");
    expect(broken.getAllByRole("button").map((button) => button.textContent)).toEqual(["Delete"]);
  });

  it("names the selected population", () => {
    renderLibrary({ selectedPopulationId: SHIPPED.id });
    expect(card(SHIPPED.name).getByRole("button", { name: "Selected" })).toBeInTheDocument();
    expect(screen.getAllByText(SHIPPED.name)).toHaveLength(2); // its card and the toolbar
  });

  it("offers to upload a table, also when the library is empty", async () => {
    const { onUpload } = renderLibrary({ populations: [] });
    expect(screen.getByText("No populations available.")).toBeInTheDocument();
    const user = userEvent.setup();
    for (const button of screen.getAllByRole("button", { name: /upload/i })) await user.click(button);
    expect(onUpload).toHaveBeenCalledTimes(2);
  });

  it("keeps the cards on screen while the list is read again", () => {
    renderLibrary({ loading: true });
    expect(screen.getByRole("article", { name: SHIPPED.name })).toBeInTheDocument();
    expect(screen.queryByText(/loading/i)).not.toBeInTheDocument();
  });

  it("says that it is loading before the first list", () => {
    renderLibrary({ loading: true, populations: [] });
    expect(screen.getByText("Loading populations…")).toBeInTheDocument();
  });

  it("puts the cards in one column on a phone", () => {
    const { container } = renderLibrary();
    expect(container.querySelector(".grid")).toHaveClass("grid-cols-1", "sm:grid-cols-2");
  });
});
