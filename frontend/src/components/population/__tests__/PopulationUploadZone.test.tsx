// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The file really leaves for the server, and the answer is shown as it is. Only the network is replaced. */

import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { mockPopulation } from "@/__tests__/mock-library";
import { PopulationUploadZone } from "@/components/population/PopulationUploadZone";

const COLUMNS = [
  { name: "income", label: "Disposable income", unit: "EUR per year", rule: "a number", required: true, energy: false },
];
const FILE = new File(["household_id,income\n1,30000\n"], "mine.csv", { type: "text/csv" });

let answer: () => Response;
const network = vi.fn<(path: string, options?: RequestInit) => Promise<Response>>(async (path) =>
  path === "/api/populations/columns?unit=household" ? Response.json(COLUMNS) : answer(),
);

beforeEach(() => {
  network.mockClear();
  vi.stubGlobal("fetch", network);
});
afterEach(() => { vi.unstubAllGlobals(); });

function open() {
  const actions = { onClose: vi.fn(), onUploaded: vi.fn(), onSelect: vi.fn() };
  render(<PopulationUploadZone unit="household" {...actions} />);
  return { ...actions, user: userEvent.setup() };
}

const uploads = () => network.mock.calls.filter(([path]) => path === "/api/populations/upload");

describe("PopulationUploadZone", () => {
  it("lists the columns of the server, with their unit", async () => {
    open();
    expect(await screen.findByRole("row", { name: /income/ })).toHaveTextContent("Disposable income, in EUR per year, a numberRequired");
    expect(screen.getByRole("link", { name: "How to prepare a table" })).toBeInTheDocument();
  });

  it("says beside the columns what a table of families cannot describe", async () => {
    render(<PopulationUploadZone unit="family" onClose={vi.fn()} onUploaded={vi.fn()} onSelect={vi.fn()} />);
    expect(await screen.findByText(/Shared custody cannot be described: each child counts in full/)).toBeInTheDocument();
  });

  it("sends the file as a form, then shows the size and the warnings of the server", async () => {
    const population = mockPopulation({ id: "mine-1", name: "mine.csv", origin: "uploaded", rows: 1, households: 40, warnings: ["There is no diesel."] });
    answer = () => Response.json(population);
    const { user, onUploaded, onSelect } = open();
    await user.upload(screen.getByLabelText("Table of households"), FILE);

    expect(await screen.findByText(/is in the library/)).toHaveTextContent("mine.csv is in the library: 1 row for 40 households.");
    expect(screen.getByText("There is no diesel.")).toBeInTheDocument();
    expect(onUploaded).toHaveBeenCalledWith(population);

    const [[, options]] = uploads();
    expect(options?.method).toBe("POST");
    expect((options?.body as FormData).get("file")).toHaveProperty("name", "mine.csv");
    // The browser has to write this header itself, with the separator of the form
    expect(new Headers(options?.headers).has("Content-Type")).toBe(false);

    await user.click(screen.getByRole("button", { name: "Use it in the scenario" }));
    expect(onSelect).toHaveBeenCalledWith("mine-1");
  });

  it("shows what is wrong, why and how to fix it, and lets the user try again", async () => {
    answer = () => Response.json(
      { error: "x", what: "mine.csv cannot be used", why: "The column household_weight is missing", fix: "Add it", status_code: 422 },
      { status: 422 },
    );
    const { user, onUploaded } = open();
    fireEvent.drop(screen.getByLabelText(/drop zone/i), { dataTransfer: { files: [FILE] } });

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("mine.csv cannot be used");
    expect(alert).toHaveTextContent("The column household_weight is missing");
    expect(alert).toHaveTextContent("Add it");
    expect(onUploaded).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "Send another file" }));
    expect(screen.getByLabelText(/drop zone/i)).toBeInTheDocument();
  });

  it("says that the file did not leave when the network fails", async () => {
    answer = () => { throw new Error("Failed to fetch"); };
    const { user } = open();
    await user.upload(screen.getByLabelText("Table of households"), FILE);
    expect(await screen.findByRole("alert")).toHaveTextContent("mine.csv was not sent");
  });

  it("closes with Escape and with the cross", async () => {
    const { user, onClose } = open();
    await user.keyboard("{Escape}");
    await user.click(screen.getByRole("button", { name: "Close" }));
    await waitFor(() => { expect(onClose).toHaveBeenCalledTimes(2); });
  });
});
