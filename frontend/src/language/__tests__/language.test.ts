// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { both, setLanguage, t } from "@/language";
import { en } from "@/language/en";
import { fr } from "@/language/fr";

/** Values for the sentences that take some: a word or a figure already written, then one and none, yes and no. */
const WRITTEN = Object.assign("7", { text: "7", lowest: "7" });
const VALUES = [WRITTEN, 1, 0];

function write(sentence: (...given: unknown[]) => unknown, value: unknown): unknown {
  try {
    return sentence(...Array<unknown>(5).fill(value));
  } catch {
    return sentence(...Array<unknown>(5).fill(WRITTEN)); // it reads the letters of a figure: a number has none
  }
}

/** Each sentence or list of a file, by its place. A sentence with values is written once for each of `VALUES`. */
function said(texts: object, place = ""): [string, string | number][] {
  return Object.entries(texts).flatMap(([name, text]: [string, unknown]): [string, string | number][] => {
    if (typeof text === "string") return [[`${place}${name}`, text]];
    if (typeof text === "function") {
      return VALUES.flatMap((value) => said({ [`${name}(${value})`]: write(text as (...given: unknown[]) => unknown, value) }, place));
    }
    if (typeof text !== "object" || text === null) return [];
    return [...(Array.isArray(text) ? [[`${place}${name}.length`, text.length] as [string, number]] : []), ...said(text, `${place}${name}.`)];
  });
}

describe("the texts of the screen", () => {
  const [english, french] = [said(en), new Map(said(fr))];

  it("say as many things in both languages, and nothing is empty", () => {
    expect([...french.keys()].sort()).toEqual(english.map(([place]) => place).sort());
    for (const [place, text] of english.filter(([place]) => place.endsWith("length"))) {
      expect([place, french.get(place)]).toEqual([place, text]);
    }
    for (const text of [...english.map(([, text]) => text), ...french.values()]) expect(text).not.toBe("");
  });

  it("are translated: this list has the few words that English and French share", () => {
    expect(english.filter(([place, text]) => typeof text === "string" && french.get(place) === text).map(([, text]) => text)).toEqual([
      "Source", "Population", "minimum", "maximum", "plus", "Page 7 / 7", "Page 1 / 1", "Page 0 / 0", "cat", "min", "max", "Type", "Sources", "Population",
      "Option", "7, 7", "1, 1", "0, 0", "Options", "Option 7", "Option 1", "Option 0", "Source", "Option", "Image", "Gain", "Part",
    ]);
  });
});

describe("the language", () => {
  const browser = vi.spyOn(navigator, "language", "get");
  /** The page loaded again. */
  const load = async () => { vi.resetModules(); return import("@/language"); };
  beforeEach(() => { localStorage.clear(); });
  afterEach(() => { setLanguage("en"); });

  it.each([["fr-CA", "fr"], ["FR", "fr"], ["en-GB", "en"], ["de-DE", "en"]])("of a browser in %s is %s at first", async (set, expected) => {
    browser.mockReturnValue(set);
    expect((await load()).language).toBe(expected);
    expect(document.documentElement.lang).toBe(expected);
  });

  it("is remembered once chosen, whatever the browser says", async () => {
    browser.mockReturnValue("fr-FR");
    (await load()).setLanguage("en");
    const again = await load();
    expect([again.language, again.t.save]).toEqual(["en", "Save"]);
  });

  it("does not change while a text is written in both, and French signs stay on their line", () => {
    setLanguage("fr");
    expect(both(() => t.sets.modified("A"))).toEqual({ en: "A (modified)", fr: "A (modifié)" });
    expect([t.save, t.colon]).toEqual(["Enregistrer", "\u00a0: "]);
    expect(both(() => document.documentElement.lang)).toBe("fr"); // the page keeps the language shown
  });
});
