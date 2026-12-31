// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * What a policy changes in the law, one number at a time. The server gives the parameters: this form knows no other
 * value. It only keeps those that differ from the law, and null for one that cannot be read: a run then waits.
 */

import { useId } from "react";

import type { Parameter } from "@/api/types";
import { Source } from "@/components/population/Source";
import { NumberInput } from "@/components/ui/number-input";
import { say, t } from "@/language";
import { cn } from "@/lib/utils";
import { fromPercent, toPercent } from "@/utils/formatters";
import { type Changes, figureText, isOutOfBounds, valueText } from "@/utils/policies";

interface ParametersFormProps {
  parameters: Parameter[];
  changes: Changes;
  onChange: (changes: Changes) => void;
}

export function ParametersForm({ parameters, changes, onChange }: ParametersFormProps) {
  const id = useId();

  function row(parameter: Parameter) {
    const { name, percent, in_force, lowest, highest } = parameter;
    const label = say(parameter.label);
    const isChanged = name in changes;
    const value = isChanged ? changes[name] : in_force;
    const [low, high] = [figureText(parameter, lowest), figureText(parameter, highest)];

    const change = (next: number | null) => {
      const others = Object.fromEntries(Object.entries(changes).filter(([other]) => other !== name));
      onChange(next === in_force ? others : { ...others, [name]: next });
    };

    return (
      <div key={name} className={cn("flex flex-wrap items-center gap-x-2 border-l-2 py-1.5 pl-2 pr-1", isChanged ? "border-blue-600 bg-blue-50" : "border-slate-200")}>
        <div className="min-w-0 flex-1 basis-44">
          <label htmlFor={`${id}-${name}`} className={cn("block text-slate-900", isChanged && "font-medium")}>{label}</label>
          <p id={`${id}-${name}-law`} className="text-slate-600">
            {t.policies.inForce(valueText(parameter, in_force))} · {t.policies.between(low, high)}
          </p>
          {isChanged ? (
            <button type="button" className="text-blue-700 underline" aria-label={t.policies.putBackOne(label)} onClick={() => { change(in_force); }}>
              {t.policies.putBack(figureText(parameter, in_force))}
            </button>
          ) : null}
        </div>
        <NumberInput
          id={`${id}-${name}`}
          value={percent && value !== null ? toPercent(value) : value}
          unit={percent ? "%" : "€"}
          problem={value !== null && isOutOfBounds(parameter, value) ? t.policies.outOfBounds(low, high) : null}
          describedBy={`${id}-${name}-law`}
          onChange={(typed = null) => { change(percent && typed !== null ? fromPercent(typed) : typed); }}
        />
        <span className="w-3 text-slate-600">{percent ? "%" : null}</span>
      </div>
    );
  }

  return (
    <div className="space-y-3 text-xs">
      {[...new Set(parameters.map(({ group }) => say(group)))].map((group) => (
        <fieldset key={group} className="space-y-1">
          <legend className="mb-1 font-medium text-slate-700">{group}</legend>
          {parameters.filter((parameter) => say(parameter.group) === group).map(row)}
        </fieldset>
      ))}
      <div className="text-slate-600">
        {[...new Set(parameters.map(({ source }) => source))].map((source) => (
          <p key={source}>{t.policies.valuesInForce}{t.colon}<Source text={source} /></p>
        ))}
        <p>{t.policies.aboutLimits}</p>
      </div>
    </div>
  );
}
