// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What the browser remembers: the scenario in progress, the last step open and the scenarios saved. */

import { isStage, type Scenario, type StageKey } from "@/types/workspace";

export const SCENARIO_KEY = "reformlab-scenario";
export const SAVED_SCENARIOS_KEY = "reformlab-scenarios";
export const STAGE_KEY = "reformlab-stage";

function read<T>(key: string): T | null {
  try {
    return JSON.parse(localStorage.getItem(key) ?? "null") as T | null;
  } catch {
    return null;
  }
}

/** Return false when the browser has no room left. */
function write(key: string, value: unknown): boolean {
  try {
    localStorage.setItem(key, JSON.stringify(value));
    return true;
  } catch {
    return false;
  }
}

export const loadScenario = () => read<Scenario>(SCENARIO_KEY);
export const storeScenario = (scenario: Scenario) => write(SCENARIO_KEY, scenario);

export const loadSavedScenarios = () => read<Scenario[]>(SAVED_SCENARIOS_KEY) ?? [];
export const storeSavedScenarios = (scenarios: Scenario[]) => write(SAVED_SCENARIOS_KEY, scenarios);

export function loadStage(): StageKey | null {
  const stage = read<string>(STAGE_KEY);
  return stage && isStage(stage) ? stage : null;
}
export const storeStage = (stage: StageKey) => write(STAGE_KEY, stage);
