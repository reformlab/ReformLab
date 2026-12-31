// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The results of one run or of several: the reader chooses what to look at and by which groups. */

import { type Dispatch, type SetStateAction, useEffect, useState } from "react";

import type { AboutRun } from "@/api/types";
import { getViews } from "@/api/views";
import { Chart } from "@/components/charts/Chart";
import { signed } from "@/components/simulation/effects";
import { ErrorAlert } from "@/components/simulation/ErrorAlert";
import {
  type Answer, chartOf, type Choice, columnOf, firstGroupOf, type Look, LOOKS, looksOf, NOTHING, type RangeOf, requestOf, TENTH, YEAR,
} from "@/components/simulation/views";
import { Choose, CHOICES } from "@/components/ui/choose";
import { Safe } from "@/components/ui/safe";
import { say, t, textsOf } from "@/language";
import { describeError } from "@/utils/errors";

export interface RunViewsProps {
  runs: { id: string; label: string; metadata: AboutRun }[];
  /** What the reader looks at: whoever shows several runs in turn keeps it from one to the next. */
  looking: [Looking, Dispatch<SetStateAction<Looking>>];
  /** All the years of the runs, and the one shown. */
  years: number[];
  year: number;
  /** The range of an amount, when it is known. */
  rangeOf?: RangeOf;
  /** Written under the image of a chart: the policy, the population. */
  source?: string;
}

export type Looking = Omit<Choice, "year">;

/** The last answers, with the choice that they answer: they stay on screen until the next ones. */
interface Shown {
  choice: Choice;
  answers: Omit<Answer, "label">[];
}

export function RunViews({ runs, looking: [chosen, setChosen], years, year, rangeOf = () => null, source }: RunViewsProps) {
  const [shown, setShown] = useState<Shown | null>(null);
  const [problem, setProblem] = useState<Error | null>(null);
  const [waiting, setWaiting] = useState(true);

  const [{ metadata }] = runs;
  const looks = looksOf(runs.map((run) => run.metadata));
  const look = looks.includes(chosen.look) ? chosen.look : looks[0];
  const columns = metadata.group_columns
    .filter(({ name }) => runs.every((run) => run.metadata.group_columns.some((column) => column.name === name)))
    .map(({ name }) => columnOf(name, metadata));
  const firstGroups = [columnOf(TENTH, metadata), ...(years.length > 1 ? [columnOf(YEAR, metadata)] : []), ...columns];
  // Another run may not have the column of the last one
  const by = firstGroups.some(({ key }) => key === chosen.by) ? chosen.by : firstGroupOf(look, years);
  const others = LOOKS[look].by ? firstGroups.filter(({ key }) => key !== by) : columns;
  const then = others.some(({ key }) => key === chosen.then) ? chosen.then : NOTHING;
  const choice: Choice = { look, by, then, year };

  // The same request is not sent twice: three of the views read the same table
  const asked = JSON.stringify([runs.map(({ id }) => id), requestOf(choice)]);
  useEffect(() => {
    let current = true;
    setProblem(null);
    setWaiting(true);
    const [ids, request] = JSON.parse(asked) as [string[], ReturnType<typeof requestOf>];
    getViews(ids, request)
      .then((views) => {
        if (current) setShown({ choice, answers: views.map((view, i) => ({ id: ids[i], view })) });
      })
      .catch((error: Error) => { if (current) setProblem(error); })
      .finally(() => { if (current) setWaiting(false); });
    return () => { current = false; };
    // `choice` changes with what is asked
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [asked]);

  // Until the next answers come, the chart stays as it was: it only reads what the answers in hand hold
  const same = shown && JSON.stringify(requestOf(shown.choice)) === JSON.stringify(requestOf(choice));
  const drawn = same ? choice : shown?.choice;
  // The name of a run can change language
  const answers = shown?.answers.flatMap((answer) => runs.filter(({ id }) => id === answer.id).map(({ label }) => ({ ...answer, label }))) ?? [];
  const warnings = [...new Set(answers.flatMap(({ view }) => view.warnings.map(say)))];
  const apart = answers.length === 1 && drawn?.look === "effect" ? answers[0].view.metadata.depends_more_on : undefined;

  return (
    <div className="space-y-3">
      <div className={CHOICES}>
        <Choose label={t.views.look} value={look} onChange={(next) => { setChosen({ ...chosen, look: next as Look }); }}
          options={looks.map((key) => ({ key, name: t.views.looks[key] }))} />
        {LOOKS[look].by ? (
          <Choose label={t.effects.by} value={by} options={firstGroups} onChange={(next) => { setChosen({ ...chosen, by: next }); }} />
        ) : null}
        {LOOKS[look].then && others.length > 0 ? (
          <Choose label={LOOKS[look].by ? t.views.then : t.views.colour} value={then} onChange={(next) => { setChosen({ ...chosen, then: next }); }}
            options={[{ key: NOTHING, name: t.views.nothing }, ...others]} />
        ) : null}
      </div>

      {problem ? (
        <>
          {runs.length > 1 ? <p className="text-xs font-semibold text-slate-900">{runs.find(({ id }) => id === problem.message)?.label}</p> : null}
          <ErrorAlert {...describeError(problem.cause, t.views.notShown)} />
        </>
      ) : null}
      {drawn && answers.length > 0 && !problem ? (
        <div className={waiting ? "opacity-50" : undefined} aria-busy={waiting}>
          <Safe chart>
            <Drawn choice={drawn} answers={answers} rangeOf={rangeOf} source={[...warnings, source].filter(Boolean).join(" · ")} />
          </Safe>
          {warnings.map((warning) => <p key={warning} className="mt-2 text-xs font-medium text-amber-800">{warning}</p>)}
          {apart && signed(apart.lowest) !== signed(apart.highest) ? (
            <p className="mt-2 text-xs text-slate-700">
              {textsOf(metadata.unit).views.dependsMore(columnOf(apart.column, metadata).name, signed(apart.lowest), signed(apart.highest))}{" "}
              <button type="button" className="font-medium text-blue-700 underline" onClick={() => { setChosen({ ...chosen, by: apart.column }); }}>{t.views.seeIt}</button>
            </p>
          ) : null}
        </div>
      ) : null}
      {answers.length === 0 && !problem ? <p role="status" className="text-xs text-slate-500">{t.views.loading}</p> : null}
    </div>
  );
}

const Drawn = ({ choice, answers, rangeOf, source }: { choice: Choice; answers: Answer[]; rangeOf: RangeOf; source?: string }) =>
  <Chart {...chartOf(choice, answers, rangeOf)} source={source} />;
