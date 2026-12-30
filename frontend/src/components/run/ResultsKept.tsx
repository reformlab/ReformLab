// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Choose what a run saves: every household, or only its results by group. */

import type { GroupColumnsResponse, Keep, Unit } from "@/api/types";
import { t, textsOf } from "@/language";
import { formatNumber } from "@/utils/formatters";
import { labelOf } from "@/utils/population";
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
  /** What the rows of the population stand for. */
  unit: Unit;
  hasPopulation: boolean;
  years: number;
  keep: Keep;
  groupBy: string[];
  onChange: (keep: Keep, groupBy: string[]) => void;
}

const SHOWN_VALUES = 6;

function valuesText({ values, labels }: GroupColumnsResponse["columns"][number]): string {
  const shown = values.slice(0, SHOWN_VALUES)
    .map((value) => (value === null || value === "" ? t.kept.empty : labelOf(labels, value)))
    .join(", ");
  return values.length > SHOWN_VALUES ? t.kept.values(shown, values.length) : shown;
}

export function ResultsKept({ about, unit, hasPopulation, years, keep, groupBy, onChange }: ResultsKeptProps) {
  const words = textsOf(unit).kept;
  const rows = (count: number) => words.rows(formatNumber(count), count === 1);
  const missing = about ? missingColumns(groupBy, about) : [];
  const toggle = (name: string, chosen: boolean) => {
    onChange(keep, chosen ? [...groupBy, name] : groupBy.filter((other) => other !== name));
  };
  const choices: { value: Keep; label: string; text: string; size: string | null }[] = [
    {
      value: "households",
      label: words.all,
      text: words.allText,
      size: about && years > 0 ? `${rows(about.rows)}, ${householdsSize(about.rows, years)}` : null,
    },
    {
      value: "groups",
      label: words.groups,
      text: words.groupsText,
      size: about && years > 0
        ? `${words.atMost(rows(groupsPerYear(groupBy, about)))}, ${groupsSize(groupsPerYear(groupBy, about), years)}`
        : null,
    },
  ];

  return (
    <fieldset className="space-y-3">
      <legend className="text-sm font-semibold text-slate-700">{words.title}</legend>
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
          <legend className="px-1 text-xs font-medium text-slate-700">{words.groupBy(MAX_COLUMNS)}</legend>
          {!hasPopulation ? <p className="text-xs text-slate-500">{t.firstAPopulation}</p> : null}
          {hasPopulation && about?.columns.length === 0 ? (
            <p className="text-xs text-slate-500">{words.noColumn}</p>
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
                {words.columnGone(name)}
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
                    {column.meaning ? `${column.name}${t.colon}` : ""}{valuesText(column)}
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
