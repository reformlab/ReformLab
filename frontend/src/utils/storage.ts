// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * What the browser remembers: the language, the scenario and the population in progress, the last step open and the
 * scenarios saved. Each tab has its own scenario and population in progress. The copy in `localStorage`, of the last one
 * that changed, is for the next tab.
 */

import type { Language } from "@/language";
import type { Inputs } from "@/utils/written-population";
import { isStage, type Scenario, type StageKey } from "@/types/workspace";

export const SCENARIO_KEY = "reformlab-scenario";
export const SAVED_SCENARIOS_KEY = "reformlab-scenarios";
export const STAGE_KEY = "reformlab-stage";
const LANGUAGE_KEY = "reformlab-language";
const POPULATION_KEY = "reformlab-population";

function read<T>(key: string, storage = localStorage): T | null {
  try {
    return JSON.parse(storage.getItem(key) ?? "null") as T | null;
  } catch {
    return null;
  }
}

/** Return false when the browser has no room left. */
function write(key: string, value: unknown, storage = localStorage): boolean {
  try {
    storage.setItem(key, JSON.stringify(value));
    return true;
  } catch {
    return false;
  }
}

/** The language that the user chose, or null. */
export function loadLanguage(): Language | null {
  const language = read<string>(LANGUAGE_KEY);
  return language === "en" || language === "fr" ? language : null;
}
export const storeLanguage = (language: Language) => write(LANGUAGE_KEY, language);

/** Whether an earlier version of the screen kept it: it cannot be read any more. */
const isOld = ({ settings, ownDecisions }: Scenario) => !settings.decisions || !ownDecisions;

export function loadScenario(): Scenario | null {
  const scenario = read<Scenario>(SCENARIO_KEY, sessionStorage) ?? read<Scenario>(SCENARIO_KEY);
  return scenario && !isOld(scenario) ? scenario : null;
}
export function storeScenario(scenario: Scenario) {
  write(SCENARIO_KEY, scenario, sessionStorage);
  write(SCENARIO_KEY, scenario);
}
/** Whether the next tab will find this scenario. Not when another tab changed its own since. */
export const isKeptForNextTab = (scenario: Scenario): boolean => JSON.stringify(read(SCENARIO_KEY)) === JSON.stringify(scenario);

export const loadSavedScenarios = () => (read<Scenario[]>(SAVED_SCENARIOS_KEY) ?? []).filter((scenario) => !isOld(scenario));
export const storeSavedScenarios = (scenarios: Scenario[]) => write(SAVED_SCENARIOS_KEY, scenarios);

/** The population that the user is making, in this tab or else in the last one that changed. */
export const loadPopulation = () => read<Inputs>(POPULATION_KEY, sessionStorage) ?? read<Inputs>(POPULATION_KEY);
export function storePopulation(inputs: Inputs | null) {
  write(POPULATION_KEY, inputs, sessionStorage);
  write(POPULATION_KEY, inputs);
}
export const isPopulationKeptForNextTab = (inputs: Inputs): boolean => JSON.stringify(read(POPULATION_KEY)) === JSON.stringify(inputs);

export function loadStage(): StageKey | null {
  const stage = read<string>(STAGE_KEY);
  return stage && isStage(stage) ? stage : null;
}
export const storeStage = (stage: StageKey) => write(STAGE_KEY, stage);
