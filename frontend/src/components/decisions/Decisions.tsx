// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * In step 3, what households can decide: which decisions are turned on, who takes them, and those of the user. An aid
 * turns its decision on, and its values are changed in step 1.
 */

import { Copy, Download, Pencil, PenLine } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import type { Decision, Policy } from "@/api/types";
import { DecisionEditor } from "@/components/decisions/DecisionEditor";
import { DecisionTable } from "@/components/decisions/DecisionTable";
import { Parameter } from "@/components/decisions/Parameter";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { DeleteButton } from "@/components/ui/delete-button";
import { useAppState } from "@/contexts/AppContext";
import { say, t, type Written } from "@/language";
import type { Scenario } from "@/types/workspace";
import { type AidChanges, askedFirst, changeable, decidedIn, decisionOf, eachDecision, followsNothing, isAid, optionText, uncapital, whyNotDecided, WRITE } from "@/utils/decisions";
import { changesOf, listText, policyFromTemplate } from "@/utils/policies";
import { saveFile } from "@/utils/save-file";
import { type ScenarioChange, turnedOn, withDraft, withoutDecision } from "@/utils/scenario";
import { type Draft, formKey, type Start, takenBefore } from "@/utils/written-decision";

/** What a button that opens the form says: whether the user already typed something there, and did not keep it. */
const begun = ({ drafts }: Scenario, start: Start, name: string): string => (drafts?.[formKey(start)] ? t.decisions.withDraft(name) : name);

export function Decisions() {
  const { scenario, decisions, populations, changeScenario, setScenario, navigateTo, detail } = useAppState();
  const { policies, populationId, settings, ownDecisions } = scenario;
  const [writing, setWriting] = useState<{ start: Start } | null>(detail === WRITE ? { start: null } : null);
  const [last, setLast] = useState<Last | null>(null);
  const close = () => {
    setWriting(null);
    if (detail === WRITE) navigateTo("run");
  };

  const known = eachDecision(decisions, populationId);
  const taken = decidedIn(policies, settings.decisions, decisions);
  const all = askedFirst(policies, settings.decisions, known).map(({ written }) => written);
  const able = (decision: Decision) => whyNotDecided(decision, populationId, populations) === null;
  const turnOn = (written: Draft, more: ScenarioChange = {}) => {
    const { change, replaced, withAid } = turnedOn(scenario, written, known);
    changeScenario({ ...change, ...more });
    setLast({ id: written.id, kept: more.ownDecisions !== undefined, replaced: replaced.map(({ name }) => name), withAid });
  };
  const turnOff = (id: string) => { changeScenario({ settings: { ...settings, decisions: settings.decisions.filter((other) => other !== id) } }); };
  const keep = (draft: Draft) => {
    const others = ownDecisions.some(({ id }) => id === draft.id);
    turnOn(draft, { ownDecisions: others ? ownDecisions.map((own) => (own.id === draft.id ? draft : own)) : [...ownDecisions, draft] });
    close();
  };

  return (
    <section aria-labelledby="decisions-title" className="space-y-2">
      <h2 id="decisions-title" className="text-sm font-semibold text-slate-700">{t.decisions.title}</h2>
      <p className="text-xs text-slate-600">{t.decisions.intro}</p>
      {known.length === 0 ? <p className="text-xs text-slate-600">{t.decisions.none}</p> : null}
      <ul className="space-y-2">
        {[...known.filter(able), ...known.filter((decision) => !able(decision))].map((decision) => (
          <DecisionLine
            key={decision.id}
            decision={decision}
            own={ownDecisions.find(({ id }) => id === decision.id) as Draft | undefined}
            on={settings.decisions.includes(decision.id)}
            onTurn={(on) => { if (on) turnOn(decision.written as Draft); else turnOff(decision.id); }}
            onWrite={(start) => { setWriting({ start }); }}
            onDelete={() => {
              // What was typed about it or from it could no longer be opened
              setScenario((now) => [{ own: decision }, { copy: decision }].reduce((next, start) => withDraft(next, formKey(start), null), now));
              changeScenario(withoutDecision(scenario, decision.id));
            }}
            taken={taken.includes(decision.id)}
            last={decision.id === last?.id ? last : null}
            follower={known.find(({ id, written }) => taken.includes(id) && takenBefore(written, all).includes(decision.id))}
            aid={policies.find((policy) => isAid(policy) && decisionOf(policy) === decision.id)}
          />
        ))}
      </ul>
      {/* One that the server no longer accepts can still be corrected */}
      {ownDecisions.filter(({ id }) => !known.some((decision) => decision.id === id)).map((own) => (
        <Button key={own.id} size="sm" variant="outline" onClick={() => { setWriting({ start: { own: own as Draft } }); }}><Pencil className="h-3.5 w-3.5" /> {begun(scenario, { own: own as Draft }, t.decisions.edit(say(own.name)))}</Button>
      ))}
      <Button size="sm" variant="outline" onClick={() => { setWriting({ start: null }); }}><PenLine className="h-3.5 w-3.5" /> {begun(scenario, null, t.decisions.write)}</Button>
      {writing ? <DecisionEditor start={writing.start} onKeep={keep} onClose={close} /> : null}
    </section>
  );
}

/** What the user did last, to a decision: wrote it or turned it on, instead of the same purchase described otherwise. */
interface Last {
  id: string;
  kept: boolean;
  replaced: Written[];
  withAid: boolean;
}

interface DecisionLineProps {
  decision: Decision;
  /** What the user wrote, when it is theirs. */
  own: Draft | undefined;
  /** Whether the user turned it on, and whether it is on: an aid also does it, and a decision that follows it. */
  on: boolean;
  taken: boolean;
  last: Last | null;
  aid: Policy | undefined;
  follower: Decision | undefined;
  onTurn: (on: boolean) => void;
  onWrite: (start: Start) => void;
  onDelete: () => void;
}

function DecisionLine({ decision, own, on, taken, last, aid, follower, onTurn, onWrite, onDelete }: DecisionLineProps) {
  const { scenario, templates, populations, changeScenario, navigateTo } = useAppState();
  const { policies, populationId } = scenario;
  const start = templates.find((template) => template.decision?.id === decision.id);
  const name = say(decision.name);
  const impossible = whyNotDecided(decision, populationId, populations);
  const box = `decision-${decision.id}`;
  const drafts = [{ own: decision }, { copy: decision }].some((one) => scenario.drafts?.[formKey(one)]);
  const withIt = [aid ? t.deletion.itsAid : null, drafts ? t.deletion.itsDrafts : null].filter((what) => what !== null);
  const whatGoes = [
    withIt.length > 0 ? t.deletion.withMore(listText(withIt)) : t.deletion.question,
    follower ? t.deletion.follower(say(follower.name)) : null,
  ].filter(Boolean).join(" ");
  const line = useRef<HTMLLIElement>(null);
  useEffect(() => { if (last?.kept) line.current?.scrollIntoView({ block: "center" }); }, [last]);
  return (
    <li ref={line} className="space-y-2 rounded-lg border border-slate-200 bg-white p-3 text-xs">
      <div className="flex flex-wrap items-start gap-x-3 gap-y-1">
        <Checkbox id={box} className="mt-0.5" checked={taken} disabled={aid !== undefined || follower !== undefined || (impossible !== null && !on)} aria-describedby={`${box}-text`}
          onChange={(event) => { onTurn(event.target.checked); }} />
        <div id={`${box}-text`} className="min-w-0 flex-1 space-y-0.5 text-slate-600">
          <label htmlFor={box} className="text-sm font-medium text-slate-900">{name}</label>
          {followsNothing(decision) ? null : <p>{t.decisions.who(uncapital(say(decision.who)))}</p>}
          <p>{t.decisions.between(decision.options.map(optionText).join(" / "))}</p>
          {last && (last.kept || last.replaced.length > 0) ? (
            <p role="status" className="font-medium text-emerald-700">
              {[last.kept ? t.editor.kept : null, last.replaced.length > 0 ? t.decisions.replaces(listText(last.replaced.map((one) => t.quoted(say(one)))), last.withAid) : null].filter(Boolean).join(" ")}
            </p>
          ) : null}
          {impossible ? <p className="text-amber-800">{impossible}</p> : null}
          {follower ? <p className="text-slate-900">{t.decisions.followedBy(say(follower.name))}</p> : null}
          {aid ? (
            <p className="text-slate-900">
              {t.decisions.byAnAid}.{" "}
              <button type="button" className="text-blue-700 underline" onClick={() => { navigateTo("policies", decision.id); }}>{t.decisions.changeInStep1}</button>
            </p>
          ) : start && changeable(decision).length > 0 ? (
            <button type="button" className="text-blue-700 underline" aria-label={t.decisions.aidIt(name)}
              onClick={() => { changeScenario({ policies: [...policies, policyFromTemplate(start, policies)] }); navigateTo("policies", decision.id); }}>
              {t.decisions.addAid}
            </button>
          ) : null}
        </div>
        {own ? <DeleteButton name={name} question={whatGoes} onDelete={onDelete} /> : null}
      </div>
      {taken && !impossible ? (
        <>
          <details>
            <summary className="cursor-pointer font-medium text-slate-700">{t.decisions.costs}</summary>
            <div className="mt-2"><DecisionTable decision={decision} changes={aid ? changesOf(aid) as AidChanges : {}} /></div>
          </details>
          <Values decision={decision} />
        </>
      ) : null}
      <div className="flex flex-wrap gap-1">
        {own ? <Button size="sm" variant="outline" aria-label={begun(scenario, { own }, t.decisions.edit(name))} onClick={() => { onWrite({ own }); }}><Pencil className="h-3.5 w-3.5" /> {begun(scenario, { own }, t.decisions.editIt)}</Button> : null}
        <Button size="sm" variant="ghost" aria-label={begun(scenario, { copy: decision }, t.decisions.copy(name))} onClick={() => { onWrite({ copy: decision }); }}><Copy className="h-3.5 w-3.5" /> {begun(scenario, { copy: decision }, t.decisions.copyIt)}</Button>
        <Button size="sm" variant="ghost" aria-label={t.decisions.export(name)} onClick={() => { exportDecision(decision); }}><Download className="h-3.5 w-3.5" /> {t.decisions.exportIt}</Button>
      </div>
    </li>
  );
}

/** Every value behind a decision, with its source and its range, then what no value says. */
function Values({ decision }: { decision: Decision }) {
  const { parameters, assumptions } = decision;
  const roles = [...new Set(parameters.map(({ role }) => say(role)))];
  return (
    <details>
      <summary className="cursor-pointer font-medium text-slate-700">{t.investment.values(parameters.length)}</summary>
      {roles.map((role) => (
        <section key={role} className="mt-2">
          <h3 className="font-semibold text-slate-900">{role}</h3>
          <ul>
            {parameters.filter((parameter) => say(parameter.role) === role).map((parameter) => <Parameter key={parameter.name} parameter={parameter} decision={decision} />)}
          </ul>
        </section>
      ))}
      <ul className="mt-2 list-disc space-y-1 pl-4 text-slate-700">
        {assumptions.map((assumption) => <li key={say(assumption)}>{say(assumption)}</li>)}
      </ul>
    </details>
  );
}

/** The same JSON as `examples/solar_panels.json` on the server, and as the window that writes a decision reads. */
function exportDecision({ name, written }: Decision) {
  saveFile(new Blob([JSON.stringify(written, null, 2)], { type: "application/json" }), `${say(name).replace(/[^\p{L}\p{N}]+/gu, "-").toLowerCase()}.json`);
}
