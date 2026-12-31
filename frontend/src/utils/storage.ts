// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * What the browser remembers: the language, the scenario in progress, the last step open, the scenarios saved, and what
 * is typed about a decision that the user has not kept yet.
 */

import type { Language } from "@/language";
import { isStage, type Scenario, type StageKey } from "@/types/workspace";
import { type Form, formKey, type Start } from "@/utils/written-decision";

export const SCENARIO_KEY = "reformlab-scenario";
export const SAVED_SCENARIOS_KEY = "reformlab-scenarios";
export const STAGE_KEY = "reformlab-stage";
const FORMS_KEY = "reformlab-decision-forms";
const LANGUAGE_KEY = "reformlab-language";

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

/** The language that the user chose, or null. */
export function loadLanguage(): Language | null {
  const language = read<string>(LANGUAGE_KEY);
  return language === "en" || language === "fr" ? language : null;
}
export const storeLanguage = (language: Language) => write(LANGUAGE_KEY, language);

/** Whether an earlier version of the screen kept it: it cannot be read any more. */
const isOld = ({ settings, ownDecisions }: Scenario) => !settings.decisions || !ownDecisions;

export function loadScenario(): Scenario | null {
  const scenario = read<Scenario>(SCENARIO_KEY);
  return scenario && !isOld(scenario) ? scenario : null;
}
export const storeScenario = (scenario: Scenario) => write(SCENARIO_KEY, scenario);

export const loadSavedScenarios = () => (read<Scenario[]>(SAVED_SCENARIOS_KEY) ?? []).filter((scenario) => !isOld(scenario));
export const storeSavedScenarios = (scenarios: Scenario[]) => write(SAVED_SCENARIOS_KEY, scenarios);

export function loadStage(): StageKey | null {
  const stage = read<string>(STAGE_KEY);
  return stage && isStage(stage) ? stage : null;
}
export const storeStage = (stage: StageKey) => write(STAGE_KEY, stage);

const loadForms = () => read<Record<string, Form>>(FORMS_KEY) ?? {};
export const loadForm = (start: Start): Form | null => loadForms()[formKey(start)] ?? null;
/** Null forgets it. */
export function storeForm(start: Start, form: Form | null) {
  const others = Object.entries(loadForms()).filter(([key]) => key !== formKey(start));
  write(FORMS_KEY, Object.fromEntries(form ? [...others, [formKey(start), form]] : others));
}
