// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Step 1: choose one or several policies and their rates. A run simulates them as shown here, saved or not. */

import { useEffect, useMemo, useRef, useState } from "react";
import { FolderOpen, Plus, Save } from "lucide-react";

import { findOverlaps, getPortfolio } from "@/api/portfolios";
import type { Decision, Policy, PolicyOverlap, Template } from "@/api/types";
import { NextStep } from "@/components/layout/NextStep";
import { OpenPolicySet, SavePolicySet } from "@/components/scenario/PolicySets";
import { PolicyCard } from "@/components/simulation/PolicyCard";
import { Button } from "@/components/ui/button";
import { useAppState } from "@/contexts/AppContext";
import { both, say, t, type Written } from "@/language";
import { decisionOf, isAid, whyNotAided, whyNotDecided, WRITE } from "@/utils/decisions";
import { toastError } from "@/utils/errors";
import { capital, isTaxReform, policiesRequest, policyFromTemplate, taxReformWith, whyNotWith, yearsOf } from "@/utils/policies";
import { isTransfer } from "@/utils/rules";
import { yearsText } from "@/utils/runs";
import { changed, whatValuesLack, whereSaved } from "@/utils/scenario";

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
  /** What an aid is for. */
  decision?: Decision;
}

/** The policies of one type to add: those of the server, and for the income tax the law itself, to be changed by hand. */
function startsOf(templates: Template[], policies: Policy[]): Start[] {
  const starts = templates.map((template): Start => ({ ...template, policy: policyFromTemplate(template, policies) }));
  if (starts.some(({ policy }) => isTransfer(policy))) {
    const own = { ...templates[0], name: both(() => t.rules.newName), default_policy: { rate_schedule: {}, amount: null } };
    return [{ name: t.rules.own, description: t.rules.ownText, policy: policyFromTemplate(own, policies) }, ...starts];
  }
  if (!isTaxReform(starts.map(({ policy }) => policy))) return starts;
  const law = taxReformWith({}, templates);
  return [...starts, { name: law.name, description: t.policies.fromLawText(templates[0].start_year), policy: law }];
}

export function PoliciesStageScreen() {
  const { templates, decisions, populations, scenario, savedScenarios, changeScenario, setScenario, replacePolicies, navigateTo, detail } = useAppState();
  const { policies, populationId, settings } = scenario;
  const [dialog, setDialog] = useState<"save" | "open" | null>(null);
  const [opening, setOpening] = useState(false);
  const [picked, setPicked] = useState<string | null>(null);
  /** The others are still being written: the server would refuse them. */
  const written = useMemo(() => policies.filter((policy) => whatValuesLack(policy, templates).length === 0), [policies, templates]);
  const overlaps = useOverlaps(written);

  // On a phone, what is added goes far under the list: bring it on screen
  const chosen = useRef<HTMLElement>(null);
  const count = useRef(policies.length);
  useEffect(() => {
    if (policies.length > count.current) chosen.current?.lastElementChild?.scrollIntoView({ block: "nearest", behavior: "smooth" });
    count.current = policies.length;
  }, [policies.length]);
  // Step 3 sends here to the aid for a decision
  const aided = policies.findIndex((policy) => isAid(policy) && decisionOf(policy) === detail);
  useEffect(() => { chosen.current?.querySelectorAll("article")[aided]?.scrollIntoView({ block: "nearest" }); }, [aided]);

  const types = [...new Set(templates.map(({ type }) => type))];
  const kind = picked ?? policies.find(({ policy_type }) => types.includes(policy_type))?.policy_type ?? types[0] ?? "";
  const ofKind = templates.filter(({ type }) => type === kind);
  const cannotBeAided = ({ decision }: Start) => (decision ? whyNotAided(decision, {}, decisions, populations) : null);
  const all = startsOf(ofKind, policies);
  // What can be added comes first
  const starts = [...all.filter((start) => !cannotBeAided(start)), ...all.filter(cannotBeAided)]
    .map((start) => ({ ...start, refused: whyNotWith(start.policy, policies, templates) }));
  // Said once when it is the same for all of them
  const refused = starts.length > 0 && starts.every((start) => start.refused === starts[0].refused) ? starts[0].refused : null;
  const reform = isTaxReform(policies);
  const cannotBeSaved = policies.length === 0 || policies.some((policy) => whatValuesLack(policy, templates).length > 0);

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

      <div className="grid gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <section aria-label={t.policies.toAdd} className="space-y-2">
          <h2 className="text-sm font-semibold text-slate-700">{t.policies.toAdd}</h2>
          {types.length > 1 ? (
            <div role="group" aria-label={t.policies.kind} className="flex flex-wrap gap-1.5">
              {types.map((one) => (
                <Button key={one} size="sm" variant={one === kind ? "default" : "outline"} aria-pressed={one === kind} onClick={() => { setPicked(one); }}>
                  {capital(say(templates.find(({ type }) => type === one)?.type_name ?? one))}
                </Button>
              ))}
            </div>
          ) : null}
          {isTaxReform([{ policy_type: kind }]) ? (
            <p className="text-xs text-slate-600">{t.policies.aboutTaxReform(ofKind[0].start_year)}</p>
          ) : null}
          {refused ? <p className="text-xs text-amber-800">{refused}</p> : null}
          {starts.map(({ refused: why, ...start }) => ({ ...start, why, noCost: cannotBeAided(start) })).map(({ name, description, policy, decision, why, noCost }) => (
            <article key={say(name)} aria-label={say(name)} className="flex items-start gap-3 rounded-lg border border-slate-200 bg-slate-50 p-3">
              <div className="min-w-0 flex-1 space-y-1">
                <h3 className="text-sm font-medium text-slate-900">{say(name)}</h3>
                <p className="text-xs text-slate-600">{say(description)}</p>
                {[
                  why === refused ? null : why,
                  noCost,
                  decision && whyNotDecided(decision, populationId, populations),
                ].filter(Boolean).map((line) => <p key={line} className="text-xs text-amber-800">{line}</p>)}
              </div>
              <Button
                size="sm"
                variant="outline"
                disabled={why !== null || noCost !== null}
                aria-label={t.policies.addOne(say(name))}
                onClick={() => { changeScenario({ policies: [...policies, policy] }); }}
              >
                <Plus className="h-3.5 w-3.5" /> {t.add}
              </Button>
            </article>
          ))}
          {isAid({ policy_type: kind }) ? (
            <p className="text-xs text-slate-700">
              {t.decisions.other}{" "}
              <button type="button" className="text-blue-700 underline" onClick={() => { navigateTo("run", WRITE); }}>{t.decisions.writeOne}</button>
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
              {reform ? t.policies.valuesFor(settings.startYear) : t.policies.valuesByYear(yearsText(settings.startYear, settings.endYear))}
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
              // and the one of a targeted aid is typed in it
              key={reform ? "reform" : isTransfer(policy) ? `${index}-rules` : `${index}-${typeof policy.name === "string" ? policy.name : policy.name.en}`}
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
