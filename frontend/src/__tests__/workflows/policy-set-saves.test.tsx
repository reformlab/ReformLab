// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * What the screen sends to save a policy set, then to save it again. Only the network is replaced.
 * tests/acceptance/test_screen_requests.py sends the same file to the real server.
 */

import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { setAuthToken } from "@/api/client";
import { PoliciesStageScreen } from "@/components/screens/PoliciesStageScreen";
import { AppProvider, useAppState } from "@/contexts/AppContext";
import saves from "../fixtures/policy-set-saves.json";

const { rate_schedule, covered_categories, exemptions, thresholds, extra_params } = saves.create.policies[0];
const TEMPLATE = {
  id: "flat-tax",
  name: "Carbon tax",
  type: "carbon_tax",
  parameter_count: 0,
  description: "",
  parameter_groups: [],
  is_custom: false,
  runtime_availability: "live_ready",
  availability_reason: null,
  default_policy: { rate_schedule, covered_categories, exemptions, thresholds, ...extra_params },
};
const ANSWERS: Record<string, unknown> = {
  "GET /api/templates": { templates: [TEMPLATE] },
  "GET /api/templates/flat-tax": TEMPLATE,
  "GET /api/populations": { populations: [] },
  "GET /api/data-fusion/sources": { sources: {} },
  "GET /api/data-fusion/merge-methods": { methods: [] },
  "POST /api/portfolios": { version_id: "v1" },
  "POST /api/portfolios/validate": { overlaps: [] },
};
const sent: [string, unknown][] = [];

function Start() {
  const { createNewScenario } = useAppState();
  return <><button onClick={() => { createNewScenario(); }}>New scenario</button><PoliciesStageScreen /></>;
}

beforeEach(() => {
  localStorage.clear();
  sent.length = 0;
  setAuthToken("token");
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    const request = `${init?.method ?? "GET"} ${url}`;
    if (/^(POST \/api\/portfolios|PUT .*)$/.test(request)) sent.push([request, JSON.parse(String(init?.body))]);
    return Promise.resolve(Response.json(ANSWERS[request] ?? []));
  }));
});
afterEach(() => { vi.unstubAllGlobals(); });

const click = (element: HTMLElement) => act(async () => { fireEvent.click(element); });
const button = (name: string) => screen.getByRole("button", { name });
const inDialog = () => within(screen.getByRole("dialog"));

it("saves a policy set, then the same one with new rates", async () => {
  await act(async () => { render(<AppProvider><Start /></AppProvider>); });
  await click(button("New scenario"));
  await click(within(screen.getByRole("region", { name: "Policy template browser" })).getByText("Carbon tax"));

  await click(button("Save"));
  fireEvent.change(inDialog().getByLabelText(/Policy set name/), { target: { value: "daily-work" } });
  await click(inDialog().getByRole("button", { name: "Save" }));

  await click(button("Expand parameters"));
  for (const year of [2026, 2027]) {
    await act(async () => {
      fireEvent.change(screen.getByLabelText(`Value for year ${year}`), { target: { value: "60" } });
    });
  }
  await click(button("Save"));
  await click(inDialog().getByRole("button", { name: "Save" }));

  expect(sent).toEqual([
    ["POST /api/portfolios", saves.create],
    ["PUT /api/portfolios/daily-work", saves.update],
  ]);
});
