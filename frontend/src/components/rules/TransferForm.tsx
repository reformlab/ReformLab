// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * The rules of a targeted aid or levy: who, how much and how many claim it, from lists of what a population describes.
 * What few policies need is closed: numbers with a name, groups of households, what the policy replaces. The server
 * says how many households it concerns, or what to correct, while the user types.
 */

import { Plus, Trash2 } from "lucide-react";
import { type ReactNode, useEffect, useState } from "react";

import { countConcerned } from "@/api/runs";
import type { Policy, Problem } from "@/api/types";
import { Choices } from "@/components/decisions/Choices";
import { Conditions } from "@/components/decisions/Conditions";
import type { ConditionColumn } from "@/components/decisions/useConditionColumns";
import { NumberEditor, type Terms } from "@/components/rules/NumberEditor";
import { RangeInputs } from "@/components/rules/RangeInputs";
import { describedBy, useTerms } from "@/components/rules/useTerms";
import { ErrorAlert } from "@/components/simulation/ErrorAlert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useAppState } from "@/contexts/AppContext";
import { say, t } from "@/language";
import { describeError } from "@/utils/errors";
import { formatCount } from "@/utils/formatters";
import { capital } from "@/utils/policies";
import {
  freeName, isWritten, NAMED, type NamedNumber, numberIn, type RuleNumber, type Rules, rulesOf, stepsOf, withGroupCalled, withNamed, withNumber,
} from "@/utils/rules";
import { runRequest } from "@/utils/scenario";

const TYPING_MS = 500;
const OTHER_RULES = "rules";

/** How many households a policy concerns in the first year, or what to correct in it. */
function useConcerned(policy: Policy, populationId: string): { count: number | null; problem: Problem | null } {
  const { scenario, templates, decisions } = useAppState();
  const [answer, setAnswer] = useState<{ asked: string; count: number | null; problem: Problem | null } | null>(null);
  const settings = { ...scenario.settings, decisions: [], keep: "households" as const };
  const asked = populationId !== "" && isWritten(rulesOf(policy))
    ? JSON.stringify(runRequest({ ...scenario, policies: [policy], populationId, settings }, templates, decisions))
    : null;
  useEffect(() => {
    if (asked === null) return undefined;
    let current = true;
    const timer = setTimeout(() => {
      countConcerned(JSON.parse(asked) as Parameters<typeof countConcerned>[0])
        .then(([count]) => { if (current) setAnswer({ asked, count, problem: null }); })
        .catch((error: unknown) => { if (current) setAnswer({ asked, count: null, problem: describeError(error, "") }); });
    }, TYPING_MS);
    return () => { current = false; clearTimeout(timer); };
  }, [asked]);
  return asked !== null && answer?.asked === asked ? answer : { count: null, problem: null };
}

export function TransferForm({ policy, years, onChange }: { policy: Policy; years: number[]; onChange: (policy: Policy) => void }) {
  const { populations, scenario, templates } = useAppState();
  const rules = rulesOf(policy);
  const { who, amount = null, take_up = 1, paid_by = "state", replaces = "", source = "" } = rules;
  const population = describedBy(scenario.populationId, populations);
  const { terms, columns } = useTerms(rules, population?.id ?? "", years);
  const { count, problem } = useConcerned(policy, population?.id ?? "");
  const change = (some: Partial<Rules>) => { onChange({ ...policy, parameters: { ...policy.parameters, ...some } }); };
  const described = say(population?.name ?? "");
  // Those of the policies that the law has too
  const laws = [...new Map(templates.flatMap(({ type, law_name }) => (law_name ? [[type, { key: type, name: capital(say(law_name)) }] as const] : []))).values()];

  /** A number typed for all can have a source and a range, once it has a name. */
  const field = (name: "amount" | "take_up", number: RuleNumber, title: string, unit: "€" | "share") => (
    <Row title={title}>
      <NumberEditor label={title} number={number} terms={terms} unit={unit} onChange={(next) => { change({ [name]: next }); }} />
      {typeof number === "number" ? (
        <button type="button" className="text-blue-700 underline" aria-label={t.rules.giveRangeOf(title)} onClick={() => { change(withNamed(rules, name, title)); }}>
          {t.rules.giveRange}
        </button>
      ) : null}
    </Row>
  );

  return (
    <div className="space-y-3 text-xs text-slate-700">
      <Row title={t.rules.kind}>
        <Choices label={t.rules.kind} value={paid_by} choices={(["state", "households"] as const).map((key) => ({ key, name: t.rules.kinds[key] }))}
          onChange={(key) => { change({ paid_by: key as Rules["paid_by"] }); }} />
      </Row>
      <Row title={t.rules.who}>
        <Conditions condition={who} columns={columns} terms={terms} own={[]} label={t.rules.who} empty={t.rules.unless} onChange={(next = {}) => { change({ who: next }); }} />
      </Row>
      {field("amount", amount, t.rules.amount, "€")}
      {field("take_up", take_up, t.rules.takeUp[paid_by], "share")}

      <NamedNumbers rules={rules} terms={terms} onChange={(next) => { onChange({ ...policy, parameters: { ...next } }); }} />
      <GroupsOfHouseholds rules={rules} terms={terms} columns={columns} onChange={(next) => { onChange({ ...policy, parameters: { ...next } }); }} />
      <details open={replaces !== "" || source !== ""}>
        <summary className="cursor-pointer font-medium text-slate-700">{t.rules.replaces}, {t.rules.source.toLowerCase()}</summary>
        <div className="mt-2 space-y-2">
          <Row title={t.rules.replaces}>
            <Choices label={t.rules.replaces} value={typeof replaces === "string" ? replaces : OTHER_RULES} onChange={(key) => { change({ replaces: key }); }} choices={[
              { key: "", name: t.rules.nothing },
              ...laws,
              ...(typeof replaces === "string" ? [] : [{ key: OTHER_RULES, name: t.rules.otherRules }]),
            ]} />
          </Row>
          <Row title={t.editor.source}>
            <Input aria-label={t.rules.source} className="h-7 text-xs" value={source} onChange={(event) => { change({ source: event.target.value }); }} />
          </Row>
        </div>
      </details>

      {problem ? <ErrorAlert {...problem} /> : (
        <p role="status" className={count === 0 ? "text-amber-800" : "text-slate-600"}>
          {!isWritten(rules, years) ? t.rules.toFill : count === null ? null
            : count === 0 ? t.rules.nobody(years[0], described) : t.rules.concerned(formatCount(count), years[0], described)}
        </p>
      )}
      {scenario.populationId === "" && population && count === null ? <p className="text-slate-600">{t.rules.columnsOf(described)}</p> : null}
    </div>
  );
}

function Row({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="grid gap-x-3 gap-y-1 sm:grid-cols-[10rem_minmax(0,1fr)]">
      <p className="pt-1 font-medium text-slate-900">{title}</p>
      <div className="min-w-0 space-y-1">{children}</div>
    </div>
  );
}

const Remove = ({ name, onClick }: { name: string; onClick: () => void }) => (
  <button type="button" aria-label={t.rules.remove(name)} onClick={onClick}><Trash2 className="h-3.5 w-3.5 text-red-600" /></button>
);

/** Numbers written once, with their source and their range. */
function NamedNumbers({ rules, terms, onChange }: { rules: Rules; terms: Terms; onChange: (rules: Rules) => void }) {
  const { values = [] } = rules;
  const put = (i: number, entry: NamedNumber) => { onChange({ ...rules, values: values.map((value, other) => (other === i ? entry : value)) }); };
  return (
    <details open={values.length > 0}>
      <summary className="cursor-pointer font-medium text-slate-700">{t.rules.numbers(values.length)}</summary>
      <div className="mt-2 space-y-2">
        <p className="text-slate-600">{t.rules.numbersText}</p>
        {values.map((entry, i) => {
          const { name, label = name, unit = "", source = "", value } = entry;
          const [title, measure] = [say(label), say(unit)];
          // A number can only start from those written before it
          const later = values.slice(i).map((other) => NAMED + other.name);
          const sign = measure.startsWith("%") ? "%" : measure === "EUR" ? "€" : undefined;
          return (
            <fieldset key={name} className="min-w-0 space-y-1.5 rounded border border-slate-200 p-2">
              <legend className="sr-only">{title}</legend>
              <div className="flex items-center gap-2">
                <Input aria-label={`${t.rules.name}${t.colon}${name}`} className="h-7 text-xs font-medium" value={title} onChange={(event) => { put(i, { ...entry, label: event.target.value }); }} />
                <Remove name={title} onClick={() => { onChange({ ...rules, values: values.filter((other) => other !== entry), variants: rules.variants?.filter(({ set }) => !(name in set)) }); }} />
              </div>
              <div className="flex flex-wrap items-start gap-x-3 gap-y-1">
                <NumberEditor label={title} number={numberIn(entry)} terms={{ ...terms, numbers: terms.numbers.filter(({ key }) => !later.includes(key)) }} unit={sign} narrow
                  onChange={(next) => { put(i, withNumber(entry, next)); }} />
                <Choices label={t.rules.unit(title)} value={measure} onChange={(key) => { put(i, { ...entry, unit: key }); }}
                  choices={[...new Set(["", "EUR", "%", measure])].map((key) => ({ key, name: key === "" ? t.rules.noUnit : key === "EUR" ? "€" : key }))} />
                {typeof value === "number" && stepsOf(entry).length === 0 ? <RangeInputs of={rules} name={name} label={title} onChange={onChange} /> : null}
              </div>
              <Input aria-label={t.editor.sourceOf(title)} placeholder={t.editor.source} className="h-7 text-xs" value={say(source)} onChange={(event) => { put(i, { ...entry, source: event.target.value }); }} />
            </fieldset>
          );
        })}
        <Button size="sm" variant="outline" onClick={() => {
          const name = freeName(t.rules.unnamed, values.map((value) => value.name));
          onChange({ ...rules, values: [...values, { name, label: name, value: null }] });
        }}><Plus className="h-3.5 w-3.5" /> {t.rules.newNumber}</Button>
      </div>
    </details>
  );
}

/** Groups made from conditions, such as bands of income: an amount can be different for each. */
function GroupsOfHouseholds({ rules, terms, columns, onChange }: { rules: Rules; terms: Terms; columns: ConditionColumn[]; onChange: (rules: Rules) => void }) {
  const { classes = {} } = rules;
  const names = Object.keys(classes);
  return (
    <details open={names.length > 0}>
      <summary className="cursor-pointer font-medium text-slate-700">{t.rules.groups(names.length)}</summary>
      <div className="mt-2 space-y-2">
        <p className="text-slate-600">{t.rules.groupsText}</p>
        {Object.entries(classes).map(([name, groups]) => {
          const put = (next: typeof groups, after = rules) => { onChange({ ...after, classes: { ...after.classes, [name]: next } }); };
          return (
            <fieldset key={name} className="min-w-0 space-y-2 rounded border border-slate-200 p-2">
              <legend className="flex items-center gap-1 px-1 font-medium">
                {name} <Remove name={name} onClick={() => { onChange({ ...rules, classes: Object.fromEntries(Object.entries(classes).filter(([other]) => other !== name)) }); }} />
              </legend>
              {groups.map((group, i) => {
                const last = i === groups.length - 1;
                return (
                  <div key={i} className="grid items-start gap-x-3 gap-y-1 sm:grid-cols-[10rem_minmax(0,1fr)]">
                    <div className="flex items-center gap-1">
                      <Input aria-label={`${name}, ${t.rules.groupName(i + 1)}`} className="h-7 text-xs" value={group.name} onChange={(event) => {
                        const next = event.target.value;
                        put(groups.map((other) => (other === group ? { ...group, name: next } : other)), withGroupCalled(rules, name, group.name, next));
                      }} />
                      {groups.length > 2 && !last ? <Remove name={group.name} onClick={() => { put(groups.filter((other) => other !== group), withGroupCalled(rules, name, group.name, null)); }} /> : null}
                    </div>
                    {last ? <p className="pt-1.5">{t.rules.others}</p> : (
                      <Conditions condition={group.who} columns={columns.filter((column) => column.name !== name)} terms={terms} own={[]} label={group.name} empty=""
                        onChange={(who = {}) => { put(groups.map((other) => (other === group ? { ...group, who } : other))); }} />
                    )}
                  </div>
                );
              })}
              <button type="button" className="inline-flex items-center gap-1 text-blue-700 underline" onClick={() => {
                const next = { name: freeName(t.rules.group(groups.length), groups.map((group) => group.name)), who: {} };
                put([...groups.slice(0, -1), next, groups[groups.length - 1]]);
              }}><Plus className="h-3 w-3" aria-hidden />{t.rules.addGroup}</button>
            </fieldset>
          );
        })}
        <Button size="sm" variant="outline" onClick={() => {
          onChange({ ...rules, classes: { ...classes, [freeName(t.rules.groupsName, names)]: [{ name: t.rules.group(1), who: {} }, { name: t.rules.others }] } });
        }}><Plus className="h-3.5 w-3.5" /> {t.rules.newGroups}</Button>
      </div>
    </details>
  );
}
