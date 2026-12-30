// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * What the screen sends to save a policy set, then to save it again. Only the network is replaced.
 * tests/acceptance/test_screen_requests.py sends the same file to the real server.
 */

import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it } from "vitest";

import saves from "../fixtures/policy-set-saves.json";
import { mockTemplate } from "../mock-library";
import { answer, click, openApp, refused, sent, sentTo } from "../open-app";

const { name, rate_schedule, covered_categories, exemptions, thresholds, extra_params } = saves.create.policies[0];
const NAME = saves.create.name;

const save = async (name: string) => {
  await click("Save these policies");
  fireEvent.change(screen.getByLabelText("Name"), { target: { value: name } });
  await click(/^Save( the changes)?$/);
};

beforeEach(async () => {
  answer({
    "GET /api/templates": { templates: [mockTemplate("Carbon tax", {
      name,
      default_policy: { rate_schedule, covered_categories, exemptions, thresholds, ...extra_params },
    })] },
    "GET /api/portfolios": [{ name: "Theirs", description: "", policy_count: 1 }],
    "POST /api/portfolios": null,
    [`PUT /api/portfolios/${encodeURIComponent(NAME)}`]: null,
  });
  await openApp("#policies");
  await click("Add Carbon tax");
});

it("saves a policy set, then the same one with new rates", async () => {
  await save(NAME);
  await waitFor(() => { expect(screen.queryByRole("dialog")).not.toBeInTheDocument(); });
  for (const year of ["2026", "2027"]) fireEvent.change(screen.getByLabelText(year), { target: { value: "60" } });
  await save(NAME);

  expect(sentTo("POST /api/portfolios")).toEqual([saves.create]);
  await waitFor(() => { expect(sentTo(`PUT /api/portfolios/${encodeURIComponent(NAME)}`)).toEqual([saves.update]); });
});

it("never replaces a set that someone else saved under this name, and says when it replaces one", async () => {
  answer({ "POST /api/portfolios": refused("Another policy set is saved under this name") });
  await save("Theirs");
  expect(await screen.findByText("Another policy set is saved under this name")).toBeInTheDocument();
  expect(sent.map(({ request }) => request)).not.toContain("PUT /api/portfolios/Theirs");

  answer({ "POST /api/portfolios": null });
  await click("Save");
  await waitFor(() => { expect(screen.queryByRole("dialog")).not.toBeInTheDocument(); });
  await click("Save these policies");
  expect(screen.getByText(/^This replaces "Theirs" for everyone/)).toBeInTheDocument();
});

it("says why a name is refused, then closes with Escape", async () => {
  answer({ "POST /api/portfolios": refused("This name is taken") });
  await save("Taken");
  expect(await within(screen.getByRole("dialog")).findByRole("alert")).toHaveTextContent("This name is taken");
  await userEvent.keyboard("{Escape}");
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(screen.getByText("Not saved")).toBeInTheDocument();
});
