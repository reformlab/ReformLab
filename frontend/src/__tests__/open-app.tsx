// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The whole application in front of a server played by the test, which answers by address. */

import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, vi } from "vitest";

import App from "@/App";
import { setAuthToken } from "@/api/client";
import type { Policy } from "@/api/types";
import { AppProvider } from "@/contexts/AppContext";
import { say, setLanguage } from "@/language";
import { runRequest } from "@/utils/scenario";
import { loadScenario } from "@/utils/storage";
import { mockPopulation, text } from "./mock-library";

/**
 * What the server answers to "GET /api/results": a value, or a function of what is sent when it changes or comes late.
 * The name of a request can end with what it asks about a run: `POST /api/views {"view":"budget","by":[],"year":2026}`.
 */
type Answers = Record<string, unknown>;

let answers: Answers = {};
/** What the screen sent, except what it only reads. */
export const sent: { request: string; body: unknown }[] = [];

export function answer(more: Answers) {
  Object.assign(answers, more);
}

/** A refusal in the words of the server. */
export const refused = (why: string, status = 409) =>
  () => Response.json({ what: text("Refused"), why: text(why), fix: text("Do something else") }, { status });

/** An answer that comes when the test says so. */
export function late(value: unknown) {
  let come: () => void = () => undefined;
  const promise = new Promise((resolve) => { come = () => { resolve(value); }; });
  return { answer: () => promise, come: () => act(async () => { come(); }) };
}

beforeEach(() => {
  setLanguage("en");
  sessionStorage.clear();
  localStorage.clear();
  window.location.hash = "";
  window.innerWidth = 1600;
  sent.length = 0;
  answers = {
    "GET /api/health": {},
    "GET /api/templates": { templates: [] },
    "GET /api/decisions": { decisions: [] },
    "GET /api/populations": { populations: [mockPopulation()] },
    "GET /api/portfolios": [],
    "GET /api/results": [],
    "POST /api/portfolios/validate": { overlaps: [] },
    "POST /api/runs/memory-check": { should_warn: false, message: "" },
  };
  vi.stubGlobal("fetch", vi.fn(async (address: string, options?: RequestInit) => {
    const request = `${options?.method ?? "GET"} ${address}`;
    const body: unknown = typeof options?.body === "string" ? JSON.parse(options.body) : options?.body;
    if (!request.startsWith("GET")) sent.push({ request, body });
    // One address can have several answers, by what is asked about the run
    const asked = `${request} ${JSON.stringify({ ...(body as object), run_id: undefined })}`;
    const name = asked in answers ? asked : request;
    // What the test forgot gets a 404, as an old server would give
    if (!(name in answers)) return Response.json({ detail: "None" }, { status: 404 });
    const value: unknown = answers[name];
    const answered: unknown = typeof value === "function" ? await value(body) : value;
    return answered instanceof Response ? answered : Response.json(answered ?? null);
  }));
});
afterEach(() => { vi.unstubAllGlobals(); });

/** Open the page as a user already logged in. `unmount` closes it. */
export async function openApp(address = "") {
  setAuthToken("token");
  window.location.hash = address;
  const page = render(<AppProvider><App /></AppProvider>);
  await screen.findByRole("banner");
  return page;
}

export const button = (name: string | RegExp) => screen.getByRole("button", { name });
export const click = async (name: string | RegExp) => { await userEvent.click(await screen.findByRole("button", { name })); };
export const sentTo = (request: string) => sent.filter((one) => one.request === request).map((one) => one.body);

/** What a run would send to the server now. */
export const simulated = () => runRequest(loadScenario()!, [], []);
/** "Tax A €44.6, Tax B €50" in the first year simulated. */
export const ratesOf = (policies: Pick<Policy, "name" | "rate_schedule">[]) =>
  policies.map(({ name, rate_schedule }) => `${say(name)} €${rate_schedule[2026]}`).join(", ");
