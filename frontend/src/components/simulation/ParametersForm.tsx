// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * What a policy changes in the law, one number at a time. The server gives the parameters: this form knows no other
 * value. It only keeps those that differ from the law, and null for one that cannot be read: a run then waits.
 */

import { useId, useState } from "react";
import { Undo2 } from "lucide-react";

import type { Parameter } from "@/api/types";
import { Source } from "@/components/population/Source";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { say, t } from "@/language";
import { cn } from "@/lib/utils";
import { formatTyped, fromPercent, toPercent } from "@/utils/formatters";
import { type Changes, figureText, isOutOfBounds, valueText } from "@/utils/policies";
import { readRate } from "@/utils/read-rate";

const read = ({ percent }: Parameter, text: string): number | string => {
  const typed = readRate(text);
  return typeof typed === "number" && percent ? fromPercent(typed) : typed;
};

/** Words mean that the text is not a number. */
const kept = (found: number | string): number | null => (typeof found === "string" ? null : found);

interface ParametersFormProps {
  parameters: Parameter[];
  changes: Changes;
  onChange: (changes: Changes) => void;
}

export function ParametersForm({ parameters, changes, onChange }: ParametersFormProps) {
  const id = useId();
  // What is being typed, such as "11,": shown as long as it does not contradict the values
  const [typed, setTyped] = useState<Record<string, string | undefined>>({});

  function row(parameter: Parameter) {
    const { name, percent, in_force, lowest, highest } = parameter;
    const label = say(parameter.label);
    const isChanged = name in changes;
    const value = isChanged ? changes[name] : in_force;
    const written = typed[name];
    const agrees = written !== undefined && kept(read(parameter, written)) === value;
    const text = agrees ? written : value === null ? "" : formatTyped(percent ? toPercent(value) : value);
    const [low, high] = [figureText(parameter, lowest), figureText(parameter, highest)];
    const problem = value === null ? String(readRate(text)) : isOutOfBounds(parameter, value) ? t.policies.outOfBounds(low, high) : null;

    const change = (next: string | null) => {
      const given = next === null ? in_force : read(parameter, next);
      const others = Object.fromEntries(Object.entries(changes).filter(([other]) => other !== name));
      setTyped((now) => ({ ...now, [name]: next ?? undefined }));
      onChange(given === in_force ? others : { ...others, [name]: kept(given) });
    };

    return (
      <div key={name} className={cn("flex flex-wrap items-center gap-x-2 border-l-2 py-1.5 pl-2 pr-1", isChanged ? "border-blue-600 bg-blue-50" : "border-slate-200")}>
        <div className="min-w-0 flex-1 basis-52">
          <label htmlFor={`${id}-${name}`} className={cn("block text-slate-900", isChanged && "font-medium")}>{label}</label>
          <p id={`${id}-${name}-law`} className="text-slate-600">
            {t.policies.inForce(valueText(parameter, in_force))} · {t.policies.between(low, high)}
          </p>
        </div>
        <Input
          id={`${id}-${name}`}
          inputMode="decimal"
          className={cn("h-7 w-24 text-right text-xs tabular-nums", problem && "border-red-400")}
          value={text}
          aria-invalid={problem !== null}
          aria-describedby={`${id}-${name}-law${problem ? ` ${id}-${name}-problem` : ""}`}
          onChange={(event) => { change(event.target.value); }}
        />
        <span className="w-3 text-slate-600">{percent ? "%" : null}</span>
        <span className="w-24">
          {isChanged ? (
            <Button size="sm" variant="ghost" className="h-7 px-2 text-xs" aria-label={t.policies.putBackOne(label)} onClick={() => { change(null); }}>
              <Undo2 className="h-3.5 w-3.5" /> {t.policies.putBack}
            </Button>
          ) : null}
        </span>
        {problem ? <p id={`${id}-${name}-problem`} role="alert" className="basis-full text-red-600">{problem}</p> : null}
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
