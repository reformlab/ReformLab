// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** How a population was made: its checks against other figures, assumptions, steps and sources. */

import type { ReactNode } from "react";

import type { PopulationDetail, RecipeAssumption, RecipeCheck, RecipeSource } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { say, t } from "@/language";
import { formatDate, formatExact, formatNumber, formatPercent } from "@/utils/formatters";
import { figuresText, valueText } from "@/utils/population";
import { Comparison, Pairs } from "./Comparison";
import { PopulationWarnings } from "./PopulationWarnings";
import { Source } from "./Source";

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-2">
      <h3 className="text-sm font-semibold text-slate-800">{title}</h3>
      {children}
    </section>
  );
}

function Check({ check }: { check: RecipeCheck }) {
  const { name, obtained, published, ours, unit, source, tolerance, passed, explanation } = check;
  const gap = published === 0 ? null : obtained / published - 1;
  // One decimal more than the published figure: rounded alike, 1.88 against 2.1 would hide the gap
  const decimals = Math.min((String(published).split(".")[1]?.length ?? 0) + 1, 4);
  return (
    <>
      <tr className="border-t border-slate-100 align-top">
        <td className="py-2 pr-4 text-slate-800">{say(name)}</td>
        <td className="whitespace-nowrap py-2 pr-4 text-right tabular-nums">{formatNumber(obtained, { decimals })}</td>
        <td className="whitespace-nowrap py-2 pr-4 text-right tabular-nums">
          {formatExact(published)}
          {ours ? <span className="block text-slate-600">{t.recipe.ours}</span> : null}
        </td>
        <td className="whitespace-nowrap py-2 pr-4">{say(unit)}</td>
        <td className="whitespace-nowrap py-2 pr-4 text-right tabular-nums">
          {gap === null ? "" : `${gap > 0 ? "+" : ""}${formatPercent(gap, { decimals: 1 })}`}
        </td>
        <td className="whitespace-nowrap py-2 pr-4 text-right tabular-nums">
          {tolerance === null ? "" : `±${formatPercent(tolerance)}`}
        </td>
        <td className="py-2 pr-4"><Badge variant={passed ? "success" : "destructive"}>{passed ? t.recipe.passes : t.recipe.fails}</Badge></td>
        <td className="py-2"><Source text={say(source)} /></td>
      </tr>
      {explanation ? <tr><td colSpan={8} className="max-w-xl pb-2 text-slate-600">{say(explanation)}</td></tr> : null}
    </>
  );
}

function Assumption({ assumption: { label, value, unit, range, source, assumption } }: { assumption: RecipeAssumption }) {
  return (
    <li className="space-y-0.5 border-t border-slate-100 py-2">
      <p className="font-medium text-slate-800">{say(label)}</p>
      <p className="tabular-nums text-slate-900">
        {valueText(value)} {unit ? <span className="text-slate-600">({say(unit)})</span> : null}
      </p>
      <p className="text-slate-700">{t.recipe.otherValues(say(range))}</p>
      {assumption ? <p className="text-slate-700">{say(assumption)}</p> : null}
      <p className="text-slate-600">
        {source ? <>{t.source}{t.colon}<Source text={say(source)} /></> : t.recipe.noSource}
      </p>
    </li>
  );
}

function SourceItem({ source: { id, title, url, file, sha256, published, downloaded, licence } }: { source: RecipeSource }) {
  const facts = [
    published && t.recipe.publishedOn(formatDate(say(published))),
    downloaded && t.recipe.readOn(formatDate(say(downloaded))),
    licence && t.recipe.licence(say(licence)),
  ].filter(Boolean).join(", ");
  return (
    <li className="space-y-0.5 border-t border-slate-100 py-2">
      <p>
        <span className="font-medium text-slate-800">{id}</span>{" "}
        <a href={url} target="_blank" rel="noreferrer" className="text-blue-700 underline">{say(title)}</a>
      </p>
      {facts ? <p className="text-slate-600"><Source text={facts} /></p> : null}
      {file ? (
        <p className="break-all text-slate-600">
          <a href={file} target="_blank" rel="noreferrer" className="text-blue-700 underline">{t.recipe.exactFile}</a>
          {sha256 ? t.recipe.fingerprint(sha256) : null}
        </p>
      ) : null}
    </li>
  );
}

export function PopulationRecipe({ population }: { population: PopulationDetail }) {
  const { origin, description, warnings, checks, assumptions, steps, sources, tables, closeness, pairs, names } = population;
  if (origin === "uploaded" && steps.length === 0) {
    return (
      <div className="space-y-4 p-6 text-xs">
        <p className="text-sm text-slate-700">
          {t.recipe.uploaded}
        </p>
        <PopulationWarnings warnings={warnings} />
      </div>
    );
  }
  const failed = checks.filter((check) => !check.passed).length;
  return (
    <div className="space-y-6 p-6 text-xs">
      <p className="max-w-3xl text-sm text-slate-700">{description ? say(description) : null}</p>
      <PopulationWarnings warnings={warnings} />

      {tables.length > 0 ? (
        <>
          <Section title={t.compared.title}><Comparison tables={tables} closeness={closeness} /></Section>
          <Section title={t.compared.pairs}><Pairs pairs={pairs} name={(column) => say(names[column] ?? column)} /></Section>
        </>
      ) : null}

      {/* The tables above are the published figures of a made population */}
      {checks.length === 0 && tables.length > 0 ? null : <Section title={t.recipe.checks}>
        {checks.length === 0 ? <p>{t.recipe.noChecks}</p> : (
          <>
            <p className="text-slate-700">
              {t.recipe.pass(checks.length - failed, checks.length)}
              {failed > 0 ? ` ${t.recipe.doNotRely}` : null}
            </p>
            <div className="overflow-x-auto">
              <table className="w-full text-slate-700">
                <thead>
                  <tr className="text-left text-slate-600">
                    <th className="pb-1 pr-4 font-medium">{t.recipe.figure}</th>
                    <th className="pb-1 pr-4 text-right font-medium">{t.recipe.obtained}</th>
                    <th className="pb-1 pr-4 text-right font-medium">{t.recipe.comparedWith}</th>
                    <th className="pb-1 pr-4 font-medium">{t.recipe.unit}</th>
                    <th className="pb-1 pr-4 text-right font-medium">{t.recipe.gap}</th>
                    <th className="pb-1 pr-4 text-right font-medium">{t.recipe.accepted}</th>
                    <th className="pb-1 pr-4 font-medium">{t.recipe.result}</th>
                    <th className="pb-1 font-medium">{t.source}</th>
                  </tr>
                </thead>
                <tbody>{checks.map((check) => <Check key={check.name.en} check={check} />)}</tbody>
              </table>
            </div>
          </>
        )}
      </Section>}

      <Section title={t.recipe.assumptions}>
        {assumptions.length === 0 ? <p>{t.recipe.noAssumptions}</p> : (
          <ul>{assumptions.map((assumption) => <Assumption key={assumption.name} assumption={assumption} />)}</ul>
        )}
      </Section>

      <Section title={t.recipe.steps}>
        {steps.length === 0 ? <p>{t.recipe.noSteps}</p> : (
          <ol className="list-decimal space-y-2 pl-4">
            {steps.map((step, i) => (
              <li key={i}>
                <p className="text-slate-700"><span className="font-medium text-slate-800">{say(step.method)}.</span> {say(step.description)}</p>
                {step.counts.length > 0 ? <p className="break-words tabular-nums text-slate-600">{figuresText(step.counts)}</p> : null}
                {step.seed === null ? null : <p className="text-slate-600">{t.recipe.seed(step.seed)}</p>}
              </li>
            ))}
          </ol>
        )}
      </Section>

      <Section title={t.recipe.sources}>
        {sources.length === 0 ? <p>{t.recipe.noSources}</p> : (
          <ul>{sources.map((source) => <SourceItem key={source.id} source={source} />)}</ul>
        )}
      </Section>
    </div>
  );
}
