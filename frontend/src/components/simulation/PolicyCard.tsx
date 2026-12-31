// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** One policy of the scenario: what it does in words, the fuels it taxes, its value for each year and what it changes in the law or in a decision. */

import { useState } from "react";
import { Trash2 } from "lucide-react";

import type { Policy } from "@/api/types";
import { Source } from "@/components/population/Source";
import { DecisionTable } from "@/components/decisions/DecisionTable";
import { TransferForm } from "@/components/rules/TransferForm";
import { ParametersForm } from "@/components/simulation/ParametersForm";
import { RateEditor } from "@/components/simulation/RateEditor";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { useAppState } from "@/contexts/AppContext";
import { say, t } from "@/language";
import { type AidChanges, whyNotAided, whyNotDecided } from "@/utils/decisions";
import { isTransfer } from "@/utils/rules";
import { changesOf, decisionIn, type Fuel, FUELS, fuelsOf, hasYearlyValues, parametersOf, policyText, withChanges } from "@/utils/policies";
import { whyNoDecision } from "@/utils/scenario";

interface PolicyCardProps {
  policy: Policy;
  years: number[];
  onChange: (policy: Policy) => void;
  onRemove: () => void;
}

export function PolicyCard({ policy, years, onChange, onRemove }: PolicyCardProps) {
  const { templates, decisions, populations, scenario } = useAppState();
  // Once, so that the list does not close while the user puts back the last value
  const [startsOpen] = useState(() => Object.keys(changesOf(policy)).length > 0);
  const name = say(policy.name);
  const taxed = fuelsOf([policy]);
  const toggle = (fuel: Fuel) => {
    const covered_categories = FUELS.filter((one) => taxed.includes(one) !== (one === fuel));
    onChange({ ...policy, parameters: { ...policy.parameters, covered_categories } });
  };
  const isTax = policy.policy_type === "carbon_tax";
  const parameters = parametersOf(policy, templates);
  const decision = decisionIn(policy, templates);
  const noDecision = whyNoDecision(policy, scenario, decisions);
  const impossible = decision
    && (whyNotDecided(decision, scenario.populationId, populations) ?? whyNotAided(decision, changesOf(policy) as AidChanges, decisions, populations));
  const written = isTransfer(policy);
  const form = written ? <TransferForm policy={policy} years={years} onChange={onChange} /> : parameters.length > 0 ? (
    <ParametersForm
      parameters={parameters}
      changes={changesOf(policy)}
      onChange={(changes) => { onChange(withChanges(policy, changes, templates)); }}
    />
  ) : decision ? (
    <>
      {impossible ? <p role="alert" className="text-xs text-amber-800">{impossible}</p> : null}
      <DecisionTable
        decision={decision}
        changes={changesOf(policy) as AidChanges}
        onChange={(changes) => { onChange({ ...policy, parameters: { ...policy.parameters, changes } }); }}
      />
    </>
  ) : noDecision ? <p role="alert" className="text-xs text-amber-800">{noDecision}</p> : null;
  return (
    <article aria-label={name} className="space-y-3 rounded-lg border border-slate-200 bg-white p-3">
      <div className="flex items-start justify-between gap-2">
        {written ? (
          // Its rules are the user's own: the name of the example would soon be wrong
          <Input aria-label={t.rules.name} className="h-7 font-semibold" value={name} onChange={(event) => { onChange({ ...policy, name: event.target.value }); }} />
        ) : <h3 className="text-sm font-semibold text-slate-900">{name}</h3>}
        <Button variant="ghost" size="sm" className="-my-1.5" aria-label={t.policies.removeOne(name)} title={t.policies.remove} onClick={onRemove}>
          <Trash2 className="h-3.5 w-3.5 text-red-600" />
        </Button>
      </div>
      {policy.parameters.source ? (
        <p className="text-xs text-slate-600">{t.policies.valuesOfReform}{t.colon}<Source text={String(policy.parameters.source)} /></p>
      ) : null}
      {hasYearlyValues(policy, templates) ? (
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
          {form ? (
            <details open={startsOpen}>
              <summary className="mb-2 cursor-pointer text-xs font-medium text-slate-700">{t.policies.scale}</summary>
              {form}
            </details>
          ) : null}
        </>
      ) : form}
    </article>
  );
}
