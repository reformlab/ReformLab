// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Step 1: choose one or several policies and their rates. A run simulates them as shown here, saved or not. */

import { useEffect, useRef, useState } from "react";
import { FolderOpen, Plus, Save } from "lucide-react";

import { findOverlaps, getPortfolio } from "@/api/portfolios";
import type { Policy, PolicyOverlap, Template } from "@/api/types";
import { NextStep } from "@/components/layout/NextStep";
import { OpenPolicySet, SavePolicySet } from "@/components/scenario/PolicySets";
import { PolicyCard } from "@/components/simulation/PolicyCard";
import { Button } from "@/components/ui/button";
import { useAppState } from "@/contexts/AppContext";
import { say, t, type Written } from "@/language";
import { toastError } from "@/utils/errors";
import { canJoin, isTaxReform, listText, policiesRequest, policyFromTemplate, taxReformWith, yearsOf } from "@/utils/policies";
import { yearsText } from "@/utils/runs";
import { changed, whatPoliciesLack, whereSaved } from "@/utils/scenario";

const TYPING_MS = 500;

/** The policies that apply to the same thing: their amounts add up, and the user must know it. */
function useOverlaps(policies: Policy[]): PolicyOverlap[] {
  const [overlaps, setOverlaps] = useState<PolicyOverlap[]>([]);
  useEffect(() => {
    let current = true;
    const timer = setTimeout(() => {
      const answer = policies.length < 2 ? Promise.resolve([]) : findOverlaps(policiesRequest(policies));
      answer.catch(() => []).then((found) => { if (current) setOverlaps(found); });
    }, policies.length < 2 ? 0 : TYPING_MS);
    return () => { current = false; clearTimeout(timer); };
  }, [policies]);
  return overlaps;
}

/** One line of the list: a policy ready to add. */
interface Start {
  name: Written;
  description: Written;
  policy: Policy;
}

/** The policies of one type to add: those of the server, and for the income tax the law itself, to be changed by hand. */
function startsOf(templates: Template[], policies: Policy[]): Start[] {
  const starts = templates.map((template): Start => ({ ...template, policy: policyFromTemplate(template, policies) }));
  if (!isTaxReform(starts.map(({ policy }) => policy))) return starts;
  const law = taxReformWith({}, templates);
  return [...starts, { name: law.name, description: t.policies.fromLawText(templates[0].start_year), policy: law }];
}

export function PoliciesStageScreen() {
  const { templates, scenario, savedScenarios, changeScenario, setScenario, replacePolicies } = useAppState();
  const { policies, settings } = scenario;
  const [dialog, setDialog] = useState<"save" | "open" | null>(null);
  const [opening, setOpening] = useState(false);
  const [picked, setPicked] = useState<string | null>(null);
  const overlaps = useOverlaps(policies);

  // On a phone, what is added goes far under the list: bring it on screen
  const chosen = useRef<HTMLElement>(null);
  const count = useRef(policies.length);
  useEffect(() => {
    if (policies.length > count.current) chosen.current?.lastElementChild?.scrollIntoView({ block: "nearest", behavior: "smooth" });
    count.current = policies.length;
  }, [policies.length]);

  const available = templates.filter((template) => template.runtime_availability === "live_ready");
  const others = templates.filter((template) => template.runtime_availability !== "live_ready");
  const types = [...new Set(available.map(({ type }) => type))];
  const kind = picked ?? policies.find(({ policy_type }) => types.includes(policy_type))?.policy_type ?? types[0] ?? "";
  const ofKind = available.filter(({ type }) => type === kind);
  const possible = canJoin(kind, policies);
  const reform = isTaxReform(policies);
  // The server keeps no reform that changes nothing, or with a value it cannot read
  const cannotBeSaved = policies.length === 0 || (reform && whatPoliciesLack(scenario, templates).length > 0);

  async function openSet(name: string) {
    setOpening(true);
    try {
      const set = await getPortfolio(name);
      // A slow answer does not erase what the user changed since the click
      setScenario((now) => (now.policies === policies
        ? { ...changed(now, { policies: set.policies }, templates), savedSet: { name, description: say(set.description), policies: set.policies }, policiesChanged: false }
        : now));
    } catch (error) {
      toastError(error, t.policies.notOpened(name));
    } finally {
      setOpening(false);
    }
  }

  return (
    <fieldset disabled={opening} aria-busy={opening} className="min-w-0 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-lg font-semibold text-slate-900">{t.policies.title}</h1>
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="outline" onClick={() => { setDialog("open"); }}>
            <FolderOpen className="h-3.5 w-3.5" /> {t.policies.open}
          </Button>
          <Button size="sm" variant="outline" disabled={cannotBeSaved} onClick={() => { setDialog("save"); }}>
            <Save className="h-3.5 w-3.5" /> {t.policies.save}
          </Button>
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <section aria-label={t.policies.toAdd} className="space-y-2">
          <h2 className="text-sm font-semibold text-slate-700">{t.policies.toAdd}</h2>
          {types.length > 1 ? (
            <div role="group" aria-label={t.policies.kind} className="flex flex-wrap gap-1.5">
              {types.map((one) => (
                <Button key={one} size="sm" variant={one === kind ? "default" : "outline"} aria-pressed={one === kind} onClick={() => { setPicked(one); }}>
                  {t.policies.kinds[one] ?? one}
                </Button>
              ))}
            </div>
          ) : null}
          {isTaxReform([{ policy_type: kind }]) ? (
            <p className="text-xs text-slate-600">{t.policies.aboutTaxReform(ofKind[0].start_year)}</p>
          ) : null}
          {possible ? null : <p className="text-xs text-amber-800">{t.policies.alone}</p>}
          {startsOf(ofKind, policies).map(({ name, description, policy }) => (
            <article key={say(name)} aria-label={say(name)} className="flex items-start gap-3 rounded-lg border border-slate-200 bg-slate-50 p-3">
              <div className="min-w-0 flex-1 space-y-1">
                <h3 className="text-sm font-medium text-slate-900">{say(name)}</h3>
                <p className="text-xs text-slate-600">{say(description)}</p>
              </div>
              <Button
                size="sm"
                variant="outline"
                disabled={!possible}
                aria-label={t.policies.addOne(say(name))}
                onClick={() => { changeScenario({ policies: [...policies, policy] }); }}
              >
                <Plus className="h-3.5 w-3.5" /> {t.add}
              </Button>
            </article>
          ))}
          {others.length > 0 ? (
            <p className="text-xs text-slate-600">
              {t.policies.notInList(
                listText(others.map(({ name }) => say(name))),
                [...new Set(others.map((template) => say(template.availability_reason ?? "")))].join(", "),
              )}
            </p>
          ) : null}
        </section>

        <section ref={chosen} aria-label={t.policies.ofScenario} className="space-y-2">
          <div className="flex items-baseline justify-between gap-2">
            <h2 className="text-sm font-semibold text-slate-700">{t.policies.ofScenario}</h2>
            {policies.length > 0 ? (
              <span className="truncate text-xs text-slate-600">{whereSaved(scenario, savedScenarios).text}</span>
            ) : null}
          </div>
          {policies.length === 0 ? (
            <p className="rounded-lg border border-dashed border-slate-300 p-6 text-center text-sm text-slate-600">
              {t.policies.none}
            </p>
          ) : (
            <p className="text-xs text-slate-600">
              {reform ? t.policies.valuesFor(settings.startYear) : t.policies.ratesFor(yearsText(settings.startYear, settings.endYear))}
            </p>
          )}
          {overlaps.length > 0 ? (
            <ul className="space-y-0.5 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
              {overlaps.map((overlap) => <li key={overlap.policy_indices.join("-")}>{say(overlap.description)}</li>)}
            </ul>
          ) : null}
          {policies.map((policy, index) => (
            <PolicyCard
              // The name of a reform follows its values: the form must stay while the user types
              key={reform ? "reform" : `${index}-${typeof policy.name === "string" ? policy.name : policy.name.en}`}
              policy={policy}
              years={yearsOf(settings)}
              onChange={(next) => { changeScenario({ policies: policies.map((other, i) => (i === index ? next : other)) }); }}
              onRemove={() => { changeScenario({ policies: policies.filter((_, i) => i !== index) }); }}
            />
          ))}
        </section>
      </div>

      <NextStep to="population" missing={policies.length === 0 ? t.policies.addFirst : null} />

      {dialog === "save" ? <SavePolicySet onClose={() => { setDialog(null); }} /> : null}
      {dialog === "open" ? (
        <OpenPolicySet
          onClose={() => { setDialog(null); }}
          onOpen={(name) => {
            setDialog(null);
            replacePolicies(() => void openSet(name));
          }}
        />
      ) : null}
    </fieldset>
  );
}
