// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * The language of the screen. `en.ts` and `fr.ts` hold what the screen says, `t` is the one shown, and `say` chooses
 * in what the server sends, which comes in both languages: changing the language asks nothing from the server.
 */

import { useSyncExternalStore } from "react";

import type { Unit } from "@/api/types";
import { loadLanguage, storeLanguage } from "@/utils/storage";
import { en } from "./en";
import { fr } from "./fr";

export type Language = "en" | "fr";
/** What a person reads, as the server and the runs keep it. */
export type Text = Record<Language, string>;
/** The same, or the words of the user, which have one language only. */
export type Written = Text | string;

/** French keeps these signs on the line of the word before. */
const typeset = (french: string): string => french.replace(/ (?=[:;?!%€»])/g, "\u00a0").replaceAll("« ", "«\u00a0");

/** The same texts, each one written by `write`. */
function rewrite<T>(texts: T, write: (text: string) => string): T {
  const change = (value: unknown): unknown => {
    if (typeof value === "string") return write(value);
    if (typeof value === "function") return (...given: unknown[]) => change(value(...given));
    if (Array.isArray(value)) return value.map(change);
    if (value === null || typeof value !== "object") return value;
    return Object.fromEntries(Object.entries(value).map(([name, inside]) => [name, change(inside)]));
  };
  return change(texts) as T;
}

const TEXTS = { en, fr: rewrite(fr, typeset) };

const OF_UNIT: Record<Exclude<Unit, "household">, Record<Language, typeof en>> = {
  tax_household: {
    en: rewrite(en, (text) => text.replace(/(?<![Tt]ax )household(?!_)/g, "tax household").replaceAll("Household", "Tax household")),
    fr: rewrite(TEXTS.fr, (text) => text
      .replace(/(m)énage(s?)/gi, (_, first: string, many: string) => `${first === "M" ? "F" : "f"}oyer${many} ${many ? "fiscaux" : "fiscal"}`)),
  },
  // A family is feminine in French: the texts that use these words must not agree with "ménages"
  family: {
    en: rewrite(en, (text) => text.replace(/(h)ousehold(s?)(?!_)/gi, (_, first: string, many: string) => `${first === "H" ? "F" : "f"}amil${many ? "ies" : "y"}`)),
    fr: rewrite(TEXTS.fr, (text) => text
      .replace(/\bun ménage/g, "une famille")
      .replace(/(m)énage/gi, (_, first: string) => `${first === "M" ? "F" : "f"}amille`)),
  },
};

export let language: Language = loadLanguage() ?? (navigator.language.toLowerCase().startsWith("fr") ? "fr" : "en");
/** What the screen says, in the language shown. Read it while drawing, never when a file is loaded. */
export let t = TEXTS[language];

const listeners = new Set<() => void>();

document.documentElement.lang = language;

/** From here on, `t` and `say` give this language. The page does not know it. */
function switchTo(next: Language): void {
  language = next;
  t = TEXTS[next];
}

export function setLanguage(next: Language): void {
  switchTo(next);
  document.documentElement.lang = next;
  storeLanguage(next);
  for (const listener of listeners) listener();
}

/** For the top of the page: everything under it is drawn again when the language changes. */
export const useLanguage = (): Language =>
  useSyncExternalStore((listener) => { listeners.add(listener); return () => { listeners.delete(listener); }; }, () => language);

/** The same texts when the population counts tax households or families, which are never called households. */
export const textsOf = (unit: Unit): typeof t => (unit === "household" ? t : OF_UNIT[unit][language]);

/** The words to show. */
export const say = (text: Written): string =>
  typeof text === "string" ? text : language === "fr" ? typeset(text.fr) : text.en;

/** What `write` gives in each language: for words that outlive the language shown, such as the name of a run. */
export function both(write: () => string): Written {
  const shown = language;
  switchTo("en");
  const english = write();
  switchTo("fr");
  const french = write();
  switchTo(shown);
  return english === french ? english : { en: english, fr: french };
}
