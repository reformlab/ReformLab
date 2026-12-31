// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The same browser with two tabs: neither loses what was made in the other one. */

import { act, renderHook } from "@testing-library/react";
import { beforeEach, expect, it } from "vitest";

import { AppProvider, useAppState } from "@/contexts/AppContext";
import { newScenario } from "@/utils/scenario";
import { SAVED_SCENARIOS_KEY } from "@/utils/storage";
import { answer } from "../open-app";

/** A tab has its own `sessionStorage`: the test puts it in place each time the tab does something. */
function openTab() {
  let kept: [string, string][] = [];
  const start = () => renderHook(() => useAppState(), { wrapper: AppProvider });
  const during = <Result,>(action: () => Result): Result => {
    sessionStorage.clear();
    kept.forEach(([key, value]) => { sessionStorage.setItem(key, value); });
    const result = action();
    kept = Object.entries(sessionStorage) as [string, string][];
    return result;
  };
  let page = during(start);
  const state = () => page.result.current;
  return {
    state,
    do: (action: (state: ReturnType<typeof useAppState>) => void) => { during(() => { act(() => { action(state()); }); }); },
    reload: () => { page.unmount(); page = during(start); },
    close: () => { page.unmount(); },
  };
}

/** Whether the browser asks before it closes one of the tabs. */
function asksToClose() {
  const event = new Event("beforeunload", { cancelable: true });
  window.dispatchEvent(event);
  return event.defaultPrevented;
}

const named = (name: string) => ({ ...newScenario(), name });
const names = (tab: ReturnType<typeof openTab>) => tab.state().savedScenarios.map(({ name }) => name);

beforeEach(() => { answer({}); });

it("a scenario saved in one tab stays when the other one saves or deletes", () => {
  const [one, other] = [openTab(), openTab()];
  one.do(({ saveScenario }) => { saveScenario(named("From one")); });
  other.do(({ saveScenario }) => { saveScenario(named("From the other")); });
  other.do(({ deleteScenario }) => { deleteScenario("Unknown"); });
  one.reload();
  expect(names(one)).toEqual(["From the other", "From one"]);
  // The browser tells the other tabs
  one.do(({ deleteScenario }) => { deleteScenario("From one"); });
  act(() => { window.dispatchEvent(new StorageEvent("storage", { key: SAVED_SCENARIOS_KEY })); });
  expect(names(other)).toEqual(["From the other"]);
});

it("each tab keeps its scenario in progress, and the next one opens the last", () => {
  const [one, other] = [openTab(), openTab()];
  const lastYear = (endYear: number) => ({ settings: { ...newScenario().settings, endYear } });
  one.do(({ changeScenario }) => { changeScenario({ ownDecisions: [{ id: "pool", name: "Pool" }] }); });
  other.do(({ changeScenario }) => { changeScenario(lastYear(2040)); });
  one.reload();
  expect(one.state().scenario).toMatchObject({ ownDecisions: [{ id: "pool" }], settings: { endYear: 2030 } });
  // The next tab opens the one of the last tab: the browser asks before this one is closed, until it is saved
  expect(asksToClose()).toBe(false);
  other.do(({ changeScenario }) => { changeScenario(lastYear(2041)); });
  expect(asksToClose()).toBe(true);
  one.do(({ scenario, saveScenario }) => { saveScenario({ ...scenario, name: "Mine" }); });
  expect(asksToClose()).toBe(false);
  other.close();
  const next = openTab();
  expect(next.state().scenario).toMatchObject({ ownDecisions: [], settings: { endYear: 2041 } });
});
