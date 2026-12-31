// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * What households choose in one run or in several: for the decision shown, what its aid costs and what it brings,
 * then the share of each option before the policies and with them, by group.
 */

import { useEffect, useState } from "react";

import { getChoices } from "@/api/decisions";
import type { AboutRun, AidOfYear, ChoicesResponse } from "@/api/types";
import { Chart } from "@/components/charts/Chart";
import { chartOfChoices, figuresOf } from "@/components/simulation/choices";
import { Figure, FIGURES } from "@/components/simulation/Figure";
import { columnOf, TENTH, YEAR } from "@/components/simulation/views";
import { Choose, CHOICES } from "@/components/ui/choose";
import { say, t } from "@/language";
import { reasonOf } from "@/utils/errors";
import { formatTotal } from "@/utils/formatters";

interface RunChoicesProps {
  runs: { id: string; label: string; metadata: AboutRun }[];
  /** All the years of the runs, and the one shown. */
  years: number[];
  year: number;
  source?: string;
}

export function RunChoices({ runs, years, year, source }: RunChoicesProps) {
  const [chosen, setChosen] = useState({ decision: "", way: "", by: TENTH });
  const [found, setFound] = useState<{ asked: string; answers: ChoicesResponse[] } | null>(null);
  const [problem, setProblem] = useState<unknown>(null);
  const [{ metadata }] = runs;
  const columns = metadata.group_columns.filter(({ name }) => runs.every((run) => run.metadata.group_columns.some((column) => column.name === name)));
  const groups = [columnOf(TENTH, metadata), ...(years.length > 1 ? [columnOf(YEAR, metadata)] : []), ...columns.map(({ name }) => columnOf(name, metadata))];
  const by = groups.some(({ key }) => key === chosen.by) ? chosen.by : TENTH;

  // The row of all households, for each year, comes with the tenths
  const asked = JSON.stringify([runs.map(({ id }) => id), by === YEAR ? TENTH : by]);
  useEffect(() => {
    let current = true;
    setProblem(null);
    const [ids, group] = JSON.parse(asked) as [string[], string];
    Promise.all(ids.map((id) => getChoices(id, group)))
      .then((answers) => { if (current) setFound({ asked, answers }); })
      .catch((error: unknown) => { if (current) setProblem(error); });
    return () => { current = false; };
  }, [asked]);

  if (problem) return <p className="text-xs text-slate-500">{t.choices.notAvailable(reasonOf(problem))}</p>;
  // Until the next answers come, those in hand stay for the figures, which do not depend on the groups
  const answers = found && found.answers.length === runs.length ? found.answers : null;
  if (!answers) return <p role="status" className="text-xs text-slate-500">{t.choices.loading}</p>;

  // Only a decision of all the runs can be compared. Those whose aid changes come first
  const decisions = Object.entries(answers[0].metadata.decisions).filter(([id]) => answers.every((answer) => id in answer.metadata.decisions));
  if (decisions.length === 0) return null;
  const aidFor = (answer: ChoicesResponse, id: string) => answer.metadata.aid.filter((row) => row.decision === id);
  const isAided = (id: string) => answers.some((answer) => aidFor(answer, id).some(({ more }) => more !== undefined));
  const [decision, about] = decisions.find(([id]) => id === chosen.decision) ?? decisions.find(([id]) => isAided(id)) ?? decisions[0];
  const ways = Object.entries(about.ways);
  const way = chosen.way in about.ways ? chosen.way : ways[0][0];
  const name = say(about.name);
  const figures = answers.map((answer) => figuresOf(aidFor(answer, decision), year));

  return (
    <section aria-label={t.choices.title(name)} className="space-y-3 rounded-lg border border-slate-200 bg-white p-3">
      <h3 className="text-base font-semibold text-slate-900">{t.choices.title(name)}</h3>
      {decisions.length > 1 ? (
        <Choose label={t.choices.decision} value={decision} options={decisions.map(([key, one]) => ({ key, name: say(one.name) }))}
          onChange={(next) => { setChosen({ ...chosen, decision: next }); }} />
      ) : null}

      {runs.length === 1 && figures[0].length > 0 ? (
        <>
          <div className={FIGURES}>{figures[0].map((figure) => <Figure key={figure.label} {...figure} />)}</div>
          <p className="text-xs text-slate-700">{[...lessGiven(aidFor(answers[0], decision), year), t.choices.changedMind, t.choices.range].join(" ")}</p>
        </>
      ) : null}
      {runs.length > 1 && figures.some((of) => of.length > 0) ? <FiguresCompared labels={runs.map(({ label }) => label)} figures={figures} /> : null}

      <div className={CHOICES}>
        <Choose label={t.effects.by} value={by} options={groups} onChange={(next) => { setChosen({ ...chosen, by: next }); }} />
        {ways.length > 1 ? (
          <Choose label={t.choices.way} value={way} options={ways.map(([key, said]) => ({ key, name: say(said) }))} onChange={(next) => { setChosen({ ...chosen, way: next }); }} />
        ) : null}
      </div>
      {found?.asked === asked ? (
        <Chart {...chartOfChoices({ decision, way, by, year }, answers.map((choices, i) => ({ label: runs[i].label, choices })), metadata)} source={source} />
      ) : <p role="status" className="text-xs text-slate-500">{t.choices.loading}</p>}
      {[about.check, by === YEAR ? null : about.by_group].map((said) => (said ? <p key={say(said)} className="text-xs text-amber-800">{say(said)}</p> : null))}
    </section>
  );
}

/** What is taken from those who choose the same all the same. */
const lessGiven = (rows: AidOfYear[], year: number): string[] => rows
  .filter((row) => row.year === year && row.withdrawn[0] > 0)
  .map(({ paid_by, withdrawn }) => t.choices.withdrawn[paid_by](formatTotal(withdrawn[0])));

/** The same figures side by side, one line for each. */
function FiguresCompared({ labels, figures }: { labels: string[]; figures: ReturnType<typeof figuresOf>[] }) {
  const names = [...new Set(figures.flatMap((of) => of.map(({ label }) => label)))];
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-right text-xs tabular-nums">
        <thead className="align-bottom text-slate-500">
          <tr><th />{labels.map((label, i) => <th key={i} className="pl-3 font-medium">{label}</th>)}</tr>
        </thead>
        <tbody>
          {names.map((name) => (
            <tr key={name} className="border-t border-slate-100 align-top">
              <th scope="row" className="py-1 text-left font-normal text-slate-700">{name}</th>
              {figures.map((of, i) => {
                const figure = of.find(({ label }) => label === name);
                return (
                  <td key={i} className="py-1 pl-3 text-slate-900">
                    {figure?.value ?? "—"}
                    {figure?.about?.split("\n").map((line) => <span key={line} className="block text-slate-500">{line}</span>)}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
