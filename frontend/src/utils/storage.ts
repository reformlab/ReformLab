// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * What the browser remembers: the language, the scenario in progress, the last step open and the scenarios saved. Each
 * tab has its own scenario in progress, and its own example families. The copy in `localStorage`, of the last one that changed, is for the next tab.
 */

import type { Language } from "@/language";
import { isPage, type PageKey, type Scenario } from "@/types/workspace";
import type { Study } from "./families";

export const SCENARIO_KEY = "reformlab-scenario";
export const SAVED_SCENARIOS_KEY = "reformlab-scenarios";
export const STAGE_KEY = "reformlab-stage";
const LANGUAGE_KEY = "reformlab-language";
const FAMILIES_KEY = "reformlab-families";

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

export function loadStage(): PageKey | null {
  const stage = read<string>(STAGE_KEY);
  return stage && isPage(stage) ? stage : null;
}
export const storeStage = (stage: PageKey) => write(STAGE_KEY, stage);

export const loadFamilies = (): Study | null => read<Study>(FAMILIES_KEY, sessionStorage);
export const storeFamilies = (study: Study) => write(FAMILIES_KEY, study, sessionStorage);
