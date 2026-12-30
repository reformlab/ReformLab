// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The results of one run or of several: the reader chooses what to look at and by which groups. */

import { useEffect, useId, useState } from "react";

import { getView } from "@/api/views";
import { Chart } from "@/components/charts/Chart";
import { ErrorAlert } from "@/components/simulation/ErrorAlert";
import {
  type Answer, chartOf, type Choice, columnOf, type Look, LOOKS, NOTHING, type RangeOf, requestOf, TENTH, YEAR,
} from "@/components/simulation/views";
import { Select } from "@/components/ui/select";
import { t } from "@/language";
import { describeError } from "@/utils/errors";

interface RunViewsProps {
  runs: { id: string; label: string }[];
  year: number;
  /** The range of an amount, when it is known. */
  rangeOf?: RangeOf;
  /** Written under the image of a chart: the policy, the population. */
  source?: string;
}

/** The last answers, with the choice that they answer: they stay on screen until the next ones. */
interface Shown {
  choice: Choice;
  answers: Answer[];
}

export function RunViews({ runs, year, rangeOf = () => null, source }: RunViewsProps) {
  const [chosen, setChosen] = useState<Omit<Choice, "year">>({ look: "effect", by: TENTH, then: NOTHING });
  const [shown, setShown] = useState<Shown | null>(null);
  const [problem, setProblem] = useState<unknown>(null);
  const [waiting, setWaiting] = useState(true);

  const choice: Choice = { ...chosen, year };
  // The same request is not sent twice: three of the views read the same table
  const asked = JSON.stringify([runs.map(({ id }) => id), requestOf(choice)]);
  useEffect(() => {
    let current = true;
    setProblem(null);
    setWaiting(true);
    const [ids, request] = JSON.parse(asked) as [string[], ReturnType<typeof requestOf>];
    Promise.all(ids.map((id) => getView(id, request)))
      .then((views) => {
        if (current) setShown({ choice, answers: views.map((view, i) => ({ id: ids[i], label: runs[i].label, view })) });
      })
      .catch((error: unknown) => { if (current) setProblem(error); })
      .finally(() => { if (current) setWaiting(false); });
    return () => { current = false; };
    // `choice` and `runs` change with what is asked
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [asked]);

  const { groups } = LOOKS[chosen.look];
  const about = shown?.answers[0].view.metadata;
  const columns = about?.group_columns
    .filter(({ name }) => shown?.answers.every(({ view }) => view.metadata.group_columns.some((column) => column.name === name)))
    .map(({ name }) => columnOf(name, about)) ?? [];
  const firstGroups = [
    { key: TENTH, name: about ? columnOf(TENTH, about).name : t.effects.tenthOfHouseholds }, { key: YEAR, name: t.views.year }, ...columns,
  ];
  const others = groups === 2 ? firstGroups.filter(({ key }) => key !== chosen.by) : columns;
  const then = others.some(({ key }) => key === chosen.then) ? chosen.then : NOTHING;
  // The answers can be those of the choice before: the chart then stays as it was
  const same = shown && JSON.stringify(requestOf(shown.choice)) === JSON.stringify(requestOf(choice));
  const drawn = shown && (same ? { ...shown, choice } : shown);

  return (
    <div className="space-y-3">
      <div className="grid grid-cols-[auto_minmax(0,1fr)] items-center gap-2 sm:flex sm:flex-wrap">
        <Choose label={t.views.look} value={chosen.look} onChange={(look) => { setChosen({ ...chosen, look: look as Look }); }}
          options={(Object.keys(LOOKS) as Look[]).map((look) => ({ key: look, name: t.views.looks[look] }))} />
        {groups === 2 ? (
          <Choose label={t.effects.by} value={chosen.by} options={firstGroups} onChange={(by) => { setChosen({ ...chosen, by }); }} />
        ) : null}
        {groups > 0 && others.length > 0 ? (
          <Choose label={groups === 2 ? t.views.then : t.views.colour} value={then} onChange={(next) => { setChosen({ ...chosen, then: next }); }}
            options={[{ key: NOTHING, name: t.views.nothing }, ...others]} />
        ) : null}
      </div>

      {problem ? <ErrorAlert {...describeError(problem, t.views.notShown)} /> : null}
      {drawn && !problem ? (
        <div className={waiting ? "opacity-50" : undefined} aria-busy={waiting}>
          <Chart {...chartOf(drawn.choice, drawn.answers, rangeOf)} source={source} />
        </div>
      ) : null}
      {!drawn && !problem ? <p role="status" className="text-xs text-slate-500">{t.views.loading}</p> : null}
    </div>
  );
}

function Choose({ label, value, options, onChange }: {
  label: string;
  value: string;
  options: { key: string; name: string }[];
  onChange: (value: string) => void;
}) {
  const id = useId();
  return (
    <>
      <label htmlFor={id} className="text-xs text-slate-500">{label}</label>
      <Select id={id} className="sm:mr-2 sm:w-auto sm:max-w-64" value={value} onChange={(event) => { onChange(event.target.value); }}>
        {options.map(({ key, name }) => <option key={key} value={key}>{name}</option>)}
      </Select>
    </>
  );
}
