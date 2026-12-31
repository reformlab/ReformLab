// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Every screen changes language with one button, on the answers of the real server: see tests/acceptance/test_screen_answers.py. */

import { act, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it } from "vitest";

import type { TenthsBy } from "@/api/types";
import App from "@/App";
import { AppProvider } from "@/contexts/AppContext";
import type { Language } from "@/language";
import { en } from "@/language/en";
import aidAnswers from "../fixtures/aid-answers.json";
import malusAnswers from "../fixtures/malus-answers.json";
import reformAnswers from "../fixtures/reform-answers.json";
import answers from "../fixtures/server-answers.json";
import transferAnswers from "../fixtures/transfer-answers.json";
import voucherAnswers from "../fixtures/voucher-answers.json";
import { answer, click, openApp } from "../open-app";

/** Words that only one of the two languages has. */
const WORDS: Record<Language, RegExp> = {
  en: /(?<![\p{L}\d_])(the|of|and|with|households?|is|are|to|for|from|years?|per|this|not|by|tax|rows?)(?![\p{L}\d_])/iu,
  fr: /(?<![\p{L}\d_])(le|la|les|des|du|et|ménages?|par|une|est|pour|avec|sur|dans|année|taxe)(?![\p{L}\d_])/iu,
};
const OTHER = { en: "fr", fr: "en" } as const;

/** What one reads or hears on the page, piece by piece, except titles of sources and lists of columns: they stay as they are. */
function pieces(): string[] {
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
  const found: string[] = [];
  while (walk.nextNode()) {
    const node = walk.currentNode;
    if (node instanceof Element) {
      found.push(...["aria-label", "title", "placeholder"].map((name) => node.getAttribute(name) ?? ""));
    } else if (!node.parentElement?.closest("style, script, cite, li > p > a")) {
      found.push(node.textContent ?? "");
    }
  }
  return found.filter((piece) => !/^\w+_\w+(, \w+)*$/.test(piece));
}

function expectOnly(language: Language) {
  expect(document.documentElement.lang).toBe(language);
  expect(pieces().filter((piece) => WORDS[OTHER[language]].test(piece))).toEqual([]);
}

const go = async (address: string) => {
  await act(async () => {
    window.location.hash = address;
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  });
};
const openAll = () => {
  document.querySelectorAll("details").forEach((details) => {
    details.open = true;
    fireEvent(details, new Event("toggle"));
  });
};

beforeEach(() => { answer(answers); });

/** One tab of a population. In jsdom the panels of the page, all of size 0, take the clicks on tabs: the keyboard opens them. */
const tab = (name: string, content: string | RegExp) => async () => {
  await openApp("#population/fr-deciles-2017");
  act(() => { screen.getByRole("tab", { name }).focus(); });
  await screen.findAllByText(content);
};
const chooseFirst = async () => {
  await userEvent.click((await screen.findAllByRole("button", { name: en.populations.choose }))[0]);
  await go("#run");
};
const TENTHS_BY = answers["POST /api/indicators/effects"].metadata.tenths_by as TenthsBy;
const PAGES: Record<string, () => Promise<unknown>> = {
  "the login page": async () => { render(<AppProvider><App /></AppProvider>); },
  "the first page": () => openApp(),
  "the policies": async () => {
    await openApp("#policies");
    await click("Add Carbon tax, paid back equally");
  },
  "the values of a reform": async () => {
    await openApp("#policies");
    await click("Income tax");
    await click("Add Income tax cut of 2020 (France)");
  },
  "the values of an energy voucher": async () => {
    await openApp("#policies");
    await click("Energy voucher");
    await click("Add Energy voucher (chèque énergie)");
    openAll();
    fireEvent.change(screen.getByLabelText("4th ceiling"), { target: { value: "12000" } });
  },
  "the values of an aid for a purchase": async () => {
    await openApp("#policies");
    await click("Aid or tax on a purchase");
    await click("Add Aid or tax: solar panels");
    openAll();
  },
  "the choices of a run with an aid": async () => {
    await PAGES["the values of an aid for a purchase"]();
    await go("#run");
    openAll();
  },
  "the values of a targeted aid": async () => {
    await openApp("#policies");
    await click("Targeted aid or levy");
    await click("Add Aid against energy poverty");
    await screen.findAllByLabelText(`${en.editor.addCondition}: ${en.rules.who}`);
    openAll();
  },
  "the choices of a run with a targeted aid": async () => {
    await PAGES["the values of a targeted aid"]();
    await go("#run");
    openAll();
  },
  "the window to write a decision": async () => {
    await PAGES["the choices of a run with an aid"]();
    await click(en.decisions.write);
    await click(en.editor.addOption);
  },
  "the choices of a run with an energy voucher": async () => {
    await PAGES["the values of an energy voucher"]();
    await go("#run");
  },
  "the choices of a run on tax households": async () => {
    await PAGES["the values of a reform"]();
    await go("#run");
  },
  "the window to save them": async () => { await PAGES["the policies"](); await click(en.policies.save); },
  "the scenarios": async () => { await PAGES["the policies"](); await click(en.scenarios.title); },
  "the populations": () => openApp("#population"),
  "the window to send a table": async () => {
    await PAGES["the populations"]();
    await click(en.populations.upload);
    await screen.findAllByText(en.upload.required);
  },
  "the rows of a population": tab(en.populations.table, /^Showing/),
  "the figures of its columns": tab(en.populations.profile, en.profile.percentiles),
  "its summary": tab(en.populations.summary, en.summary.overview),
  "its sources": tab(en.sourcesAndChecks, en.recipe.checks),
  "the choices of a run": async () => {
    await PAGES["the populations"]();
    await chooseFirst();
    await userEvent.click(await screen.findByLabelText(en.kept.groups));
    await userEvent.click(screen.getByRole("checkbox", { name: "Car" }));
    openAll();
  },
  "a refusal": async () => {
    answer({ "POST /api/runs": () => Response.json(REFUSAL, { status: 422 }) });
    await PAGES["the policies"]();
    await go("#population");
    await chooseFirst();
    await click(en.run.title);
    await screen.findByText(REFUSAL.what.en);
  },
  "the results of a run": async () => {
    await openApp("#results/run-1");
    await screen.findByText(en.effects.whereRange);
    openAll();
    await screen.findByText(en.equipment.leftOut);
    await screen.findByText(en.details.started);
  },
  ...Object.fromEntries((["effect", "winners", "share", "spread", "distribution", "points", "budget"] as const).map((look) => [
    `the view "${en.views.looks[look]}" of a run`,
    async () => {
      await openApp("#results/run-1");
      await userEvent.selectOptions(await screen.findByLabelText(en.views.look), en.views.looks[look]);
      await screen.findByRole("heading", { name: en.views.questions[look](false, TENTHS_BY) });
      await click(en.charts.figures);
    },
  ])),
  "the results of a reform": async () => {
    answer(reformAnswers);
    await openApp("#results/run-1");
    await screen.findByText(en.effects.whereRange);
    openAll();
    await screen.findByText(en.details.started);
  },
  "the results of an energy voucher": async () => {
    answer(voucherAnswers);
    await openApp("#results/run-1");
    await screen.findByText(en.effects.whereRange);
    openAll();
    await screen.findByText(en.details.started);
  },
  "the results of an aid for a purchase": async () => {
    answer(aidAnswers);
    await openApp("#results/run-1");
    await screen.findByText(en.effects.whereRange);
    openAll();
    await screen.findByRole("heading", { name: en.views.questions.aid(false, null, false) });
  },
  "the results of a targeted aid": async () => {
    answer(transferAnswers);
    await openApp("#results/run-1");
    await screen.findByText(en.effects.whereRange);
    openAll();
    await screen.findByText(en.details.started);
  },
  "the results of a tax on a purchase": async () => {
    answer(malusAnswers);
    await openApp("#results/run-1");
    await screen.findByText(en.effects.whereRange);
    openAll();
    await screen.findByRole("heading", { name: en.views.questions.aid(false, null, true) });
  },
  "runs side by side": async () => {
    answer({ "GET /api/results": [...answers["GET /api/results"], { ...answers["GET /api/results"][0], run_id: "run-2" }] });
    await openApp("#results");
    for (const box of await screen.findAllByRole("checkbox")) await userEvent.click(box);
    await screen.findByText(en.comparison.title);
  },
};
const REFUSAL = {
  what: { en: "The run is refused", fr: "La simulation est refusée" },
  why: { en: "The first year is over", fr: "La première année est passée" },
  fix: { en: "Choose another year", fr: "Choisissez une autre année" },
};

it.each(Object.keys(PAGES))("%s changes language with one button, and mixes none", async (name) => {
  await PAGES[name]();
  expectOnly("en");
  await click("Français");
  expectOnly("fr");
});
