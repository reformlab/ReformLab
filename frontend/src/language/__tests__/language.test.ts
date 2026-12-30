// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { both, setLanguage, t } from "@/language";
import { en } from "@/language/en";
import { fr } from "@/language/fr";

/** Each sentence or list of a file, by its place. Sentences with values are functions: the type check compares them. */
function said(texts: object, place = ""): [string, string | number][] {
  return Object.entries(texts).flatMap(([name, text]: [string, unknown]) => [
    ...(Array.isArray(text) ? [[`${place}${name}.length`, text.length] as [string, number]] : []),
    ...(typeof text === "string" ? [[`${place}${name}`, text] as [string, string]] : []),
    ...(typeof text === "object" && text !== null ? said(text, `${place}${name}.`) : []),
  ]);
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

  it("are translated: what is the same in both languages is in this list", () => {
    expect(english.filter(([place, text]) => typeof text === "string" && french.get(place) === text).map(([, text]) => text)).toEqual([
      "Source", "Population", "cat", "Type", "Sources", "Population", "Part",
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
  });
});
