// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Choose what a run saves: every household, or only its results by group. */

import type { GroupColumnsResponse, Keep } from "@/api/types";
import { formatNumber } from "@/utils/formatters";
import {
  columnLabel,
  groupsPerYear,
  groupsSize,
  householdsSize,
  MAX_COLUMNS,
  missingColumns,
} from "@/utils/results-kept";

interface ResultsKeptProps {
  /** The columns of the population, or null while they are unknown. */
  about: GroupColumnsResponse | null;
  hasPopulation: boolean;
  years: number;
  keep: Keep;
  groupBy: string[];
  onChange: (keep: Keep, groupBy: string[]) => void;
}

const SHOWN_VALUES = 6;

function valuesText(values: GroupColumnsResponse["columns"][number]["values"]): string {
  const shown = values.slice(0, SHOWN_VALUES).map((value) => (value === null || value === "" ? "empty" : String(value)));
  return values.length > SHOWN_VALUES ? `${shown.join(", ")}… (${values.length} values)` : shown.join(", ");
}

export function ResultsKept({ about, hasPopulation, years, keep, groupBy, onChange }: ResultsKeptProps) {
  const rows = (count: number) => `${formatNumber(count)} ${count === 1 ? "row" : "rows"} per year`;
  const missing = about ? missingColumns(groupBy, about) : [];
  const toggle = (name: string, chosen: boolean) => {
    onChange(keep, chosen ? [...groupBy, name] : groupBy.filter((other) => other !== name));
  };
  const choices: { value: Keep; label: string; text: string; size: string | null }[] = [
    {
      value: "households",
      label: "Keep every household",
      text: "You can export the households, and choose later the column that groups the results.",
      size: about && years > 0 ? `${rows(about.rows)}, ${householdsSize(about.rows, years)}` : null,
    },
    {
      value: "groups",
      label: "Keep groups only",
      text: "Totals by year and tenth of households, and by the columns you choose. The effects, the budget and the range are the same. No export of the households, and no other column later.",
      size: about && years > 0
        ? `At most ${rows(groupsPerYear(groupBy, about))}, ${groupsSize(groupsPerYear(groupBy, about), years)}`
        : null,
    },
  ];

  return (
    <fieldset className="space-y-3">
      <legend className="text-sm font-semibold text-slate-700">Results kept</legend>
      {choices.map(({ value, label, text, size }) => (
        <div key={value} className="flex items-start gap-3">
          <input
            type="radio"
            id={`keep-${value}`}
            name="keep"
            className="mt-1.5 border-slate-300"
            checked={keep === value}
            aria-describedby={`keep-${value}-text`}
            onChange={() => { onChange(value, groupBy); }}
          />
          <div>
            <label htmlFor={`keep-${value}`} className="text-sm text-slate-700">{label}</label>
            <p id={`keep-${value}-text`} className="text-xs text-slate-500">
              {text}{size ? <span className="block tabular-nums">{size}</span> : null}
            </p>
          </div>
        </div>
      ))}

      {keep === "groups" ? (
        <fieldset className="space-y-2 rounded-lg border border-slate-200 bg-white p-3">
          <legend className="px-1 text-xs font-medium text-slate-700">Group by tenth, and by up to {MAX_COLUMNS} columns</legend>
          {!hasPopulation ? <p className="text-xs text-slate-500">Choose a population first.</p> : null}
          {hasPopulation && about?.columns.length === 0 ? (
            <p className="text-xs text-slate-500">
              This population has no column to group by. The results are kept by tenth of households.
            </p>
          ) : null}
          {missing.map((name) => (
            <div key={name} className="flex items-start gap-3">
              <input
                type="checkbox"
                id={`group-by-${name}`}
                className="mt-0.5 rounded border-slate-300"
                checked
                onChange={() => { toggle(name, false); }}
              />
              <label htmlFor={`group-by-${name}`} role="alert" className="text-xs text-red-600">
                This population has no column {name} to group by: untick it.
              </label>
            </div>
          ))}
          {about?.columns.map((column) => {
            const chosen = groupBy.includes(column.name);
            return (
              <div key={column.name} className="flex items-start gap-3">
                <input
                  type="checkbox"
                  id={`group-by-${column.name}`}
                  className="mt-0.5 rounded border-slate-300"
                  checked={chosen}
                  disabled={!chosen && groupBy.length >= MAX_COLUMNS}
                  aria-describedby={`group-by-${column.name}-values`}
                  onChange={(event) => { toggle(column.name, event.target.checked); }}
                />
                <div className="min-w-0 text-xs">
                  <label htmlFor={`group-by-${column.name}`} className="text-slate-700">{columnLabel(column)}</label>
                  <p id={`group-by-${column.name}-values`} className="break-words text-slate-500">
                    {column.meaning ? `${column.name}: ` : ""}{valuesText(column.values)}
                  </p>
                </div>
              </div>
            );
          })}
        </fieldset>
      ) : null}
    </fieldset>
  );
}
