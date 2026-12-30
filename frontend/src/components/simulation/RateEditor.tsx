// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * The rate of a tax for each year simulated. A year without a rate that can be read has none, and says so:
 * a run without a rate for a year is refused.
 */

import { useId, useState } from "react";

import type { Policy } from "@/api/types";
import { Input } from "@/components/ui/input";
import { readRate } from "@/utils/read-rate";

interface RateEditorProps {
  rates: Policy["rate_schedule"];
  years: number[];
  onChange: (rates: Policy["rate_schedule"]) => void;
}

export function RateEditor({ rates, years, onChange }: RateEditorProps) {
  const id = useId();
  // What is being typed, such as "44.": shown as long as it does not contradict the rates
  const [typed, setTyped] = useState<Record<string, string>>({});
  const [typedEvery, setTypedEvery] = useState<string | null>(null);

  const textOf = (year: number): string => {
    const read = typed[year] === undefined ? null : readRate(typed[year]);
    const upToDate = typeof read === "string" ? rates[year] === undefined : read === rates[year];
    return upToDate ? typed[year] : String(rates[year] ?? "");
  };
  const typeYear = (year: number, text: string) => {
    const rate = readRate(text);
    const next = { ...rates };
    if (typeof rate === "number") next[year] = rate;
    else delete next[year];
    setTyped({ ...typed, [year]: text });
    setTypedEvery(null);
    onChange(next);
  };

  const common = years.every((year) => rates[year] === rates[years[0]]) ? rates[years[0]] : undefined;
  const readEvery = typedEvery === null ? null : readRate(typedEvery);
  const noRate = years.every((year) => rates[year] === undefined);
  const everyUpToDate = typeof readEvery === "number" ? readEvery === common : noRate || typedEvery === "";
  const every = typedEvery !== null && everyUpToDate ? typedEvery : String(common ?? "");
  const everyProblem = every && typeof readEvery === "string" && noRate ? readEvery : null;
  const typeEvery = (text: string) => {
    const rate = readRate(text);
    setTyped({});
    setTypedEvery(text);
    // The years that are not simulated follow, in case the user simulates them later
    if (typeof rate === "number") {
      onChange(Object.fromEntries([...Object.keys(rates), ...years].map((year) => [year, rate])));
    } else if (text !== "") {
      // The years do not keep what was typed before: a run waits until this can be read
      onChange(Object.fromEntries(Object.entries(rates).filter(([year]) => !years.includes(Number(year)))));
    }
  };

  return (
    <fieldset className="space-y-2">
      <legend className="text-xs font-medium text-slate-700">Rate, in € per tonne of CO2</legend>
      <div className="flex items-center gap-2 text-xs text-slate-700">
        <label htmlFor={`${id}-every`}>The same every year</label>
        <Input
          id={`${id}-every`}
          inputMode="decimal"
          className="h-7 w-24 text-xs tabular-nums"
          value={every}
          placeholder="or by year:"
          onChange={(event) => { typeEvery(event.target.value); }}
        />
        {everyProblem ? <span role="alert" className="text-red-600">{everyProblem}</span> : null}
      </div>
      <div className="grid grid-cols-[repeat(auto-fill,minmax(5.5rem,1fr))] gap-2">
        {years.map((year) => {
          const problem = rates[year] === undefined && !everyProblem ? readRate(textOf(year)) : null;
          return (
            <div key={year}>
              <label htmlFor={`${id}-${year}`} className="block text-xs text-slate-500">{year}</label>
              <Input
                id={`${id}-${year}`}
                inputMode="decimal"
                className={`h-7 text-xs tabular-nums ${problem === null ? "" : "border-red-400"}`}
                value={textOf(year)}
                aria-invalid={problem !== null}
                aria-describedby={problem === null ? undefined : `${id}-${year}-problem`}
                onChange={(event) => { typeYear(year, event.target.value); }}
              />
              {problem === null ? null : <p id={`${id}-${year}-problem`} className="mt-0.5 text-xs text-red-600">{problem}</p>}
            </div>
          );
        })}
      </div>
    </fieldset>
  );
}
