// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** One policy of the scenario: what it does in words, the fuels it taxes and its rate, or what it changes in the law. */

import { useState } from "react";
import { Trash2 } from "lucide-react";

import type { Policy } from "@/api/types";
import { Source } from "@/components/population/Source";
import { ParametersForm } from "@/components/simulation/ParametersForm";
import { RateEditor } from "@/components/simulation/RateEditor";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { useAppState } from "@/contexts/AppContext";
import { say, t } from "@/language";
import { type Changes, changesOf, type Fuel, FUELS, fuelsOf, isTaxReform, parametersOf, policyText, taxReformWith } from "@/utils/policies";

interface PolicyCardProps {
  policy: Policy;
  years: number[];
  onChange: (policy: Policy) => void;
  onRemove: () => void;
}

export function PolicyCard({ policy, years, onChange, onRemove }: PolicyCardProps) {
  const { templates } = useAppState();
  // Once, so that the list does not close while the user puts back the last value
  const [startsOpen] = useState(() => Object.keys(changesOf(policy)).length > 0);
  const name = say(policy.name);
  const taxed = fuelsOf([policy]);
  const toggle = (fuel: Fuel) => {
    const covered_categories = FUELS.filter((one) => taxed.includes(one) !== (one === fuel));
    onChange({ ...policy, parameters: { ...policy.parameters, covered_categories } });
  };
  const isTax = policy.policy_type === "carbon_tax";
  const form = (onValues: (changes: Changes) => void) => (
    <ParametersForm parameters={parametersOf(policy, templates)} changes={changesOf(policy)} onChange={onValues} />
  );
  return (
    <article aria-label={name} className="space-y-3 rounded-lg border border-slate-200 bg-white p-3">
      <div className="flex items-start justify-between gap-2">
        <h3 className="text-sm font-semibold text-slate-900">{name}</h3>
        <Button variant="ghost" size="sm" className="-my-1.5" aria-label={t.policies.removeOne(name)} title={t.policies.remove} onClick={onRemove}>
          <Trash2 className="h-3.5 w-3.5 text-red-600" />
        </Button>
      </div>
      {isTaxReform([policy]) ? (
        <>
          {policy.parameters.source ? (
            <p className="text-xs text-slate-600">{t.policies.valuesOfReform}{t.colon}<Source text={String(policy.parameters.source)} /></p>
          ) : null}
          {form((changes) => { onChange(taxReformWith(changes, templates)); })}
        </>
      ) : (
        <>
          <ul className="space-y-1 text-xs text-slate-700">
            {policyText(policy, templates).map((line) => <li key={line}>{line}</li>)}
          </ul>
          {isTax ? (
            <fieldset className="space-y-1 text-xs text-slate-700">
              <legend className="mb-1 font-medium">{t.policies.fuelsTaxed}</legend>
              <div className="flex flex-wrap gap-x-4 gap-y-1">
                {FUELS.map((fuel) => (
                  <label key={fuel} className="flex items-center gap-1.5">
                    <Checkbox checked={taxed.includes(fuel)} onChange={() => { toggle(fuel); }} /> {t.fuels[fuel]}
                  </label>
                ))}
              </div>
              {taxed.length === 0 ? <p role="alert" className="text-red-600">{t.policies.tickFuel}</p> : null}
            </fieldset>
          ) : null}
          <RateEditor
            label={isTax ? t.policies.rate : t.policies.multiplier}
            rates={policy.rate_schedule}
            years={years}
            onChange={(rate_schedule) => { onChange({ ...policy, rate_schedule }); }}
          />
          {isTax ? null : (
            <details open={startsOpen}>
              <summary className="mb-2 cursor-pointer text-xs font-medium text-slate-700">{t.policies.scale}</summary>
              {form((changes) => { onChange({ ...policy, parameters: { ...policy.parameters, changes } }); })}
            </details>
          )}
        </>
      )}
    </article>
  );
}
