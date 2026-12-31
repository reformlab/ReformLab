// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * The window where a user writes a decision, from a copy, a file or nothing: who chooses, the options, and each value
 * with its source and its range. The server checks it while the user types, and says where a mistake is. The scenario
 * holds what is typed: closing the window loses nothing.
 */

import { Plus, Trash2 } from "lucide-react";
import { type ReactNode, useEffect, useState } from "react";

import { checkDecision } from "@/api/decisions";
import { getGroupColumns } from "@/api/runs";
import type { Decision, InvestmentParameter, Problem } from "@/api/types";
import { Conditions } from "@/components/decisions/Conditions";
import { ValueInput } from "@/components/decisions/ValueInput";
import { ErrorAlert } from "@/components/simulation/ErrorAlert";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { NumberInput } from "@/components/ui/number-input";
import { Question } from "@/components/ui/question";
import { Select } from "@/components/ui/select";
import { useAppState } from "@/contexts/AppContext";
import { useAboutPopulation } from "@/hooks/useAboutPopulation";
import { both, say, t } from "@/language";
import { cn } from "@/lib/utils";
import { type Column, columnsOf, filledBy } from "@/utils/columns";
import { askedFirst, eachDecision } from "@/utils/decisions";
import { describeError } from "@/utils/errors";
import { withDraft } from "@/utils/scenario";
import {
  aidAbovePrice, behind, copyOf, type Draft, emptyDecision, type End, type Field, FIELDS, type Form, formKey, isComplete, newId, ownColumns, rangeEnd,
  readFile, sent, type Start, takenBefore, withField, withNamedOption, withOption, withoutOption, withRangeEnd, withValue,
  type WrittenValue,
} from "@/utils/written-decision";

const TYPING_MS = 500;
const EMPTY = "";
const FILE = " file";

interface DecisionEditorProps {
  start: Start;
  onKeep: (draft: Draft) => void;
  onClose: () => void;
}

/** What the server says of a decision: what it is, or what to correct. */
function useCheck(draft: Draft, before: (string | Draft)[]): { read: Decision | null; problem: Problem | null; checking: boolean } {
  const [answer, setAnswer] = useState<{ asked: string; read: Decision | null; problem: Problem | null } | null>(null);
  const asked = isComplete(draft) ? JSON.stringify([sent(draft), before]) : null;
  useEffect(() => {
    if (asked === null) return undefined;
    let current = true;
    const timer = setTimeout(() => {
      const [written, first] = JSON.parse(asked) as [Draft, (string | Draft)[]];
      checkDecision(written, first)
        .then((read) => { if (current) setAnswer({ asked, read, problem: null }); })
        .catch((error: unknown) => { if (current) setAnswer({ asked, read: null, problem: describeError(error, "") }); });
    }, TYPING_MS);
    return () => { current = false; clearTimeout(timer); };
  }, [asked]);
  const known = asked !== null && answer?.asked === asked;
  return { read: known ? answer.read : null, problem: known ? answer.problem : null, checking: asked !== null && !known };
}

export function DecisionEditor({ start, onKeep, onClose }: DecisionEditorProps) {
  const { decisions, populations, scenario, setScenario } = useAppState();
  const known = askedFirst(scenario.policies, scenario.settings.decisions, eachDecision(decisions, scenario.populationId));
  const others = known.filter(({ id }) => !start || !("own" in start) || id !== start.own.id);
  const begun = (from: string, opened: Draft): Form => ({ from, opened, draft: opened });
  const key = formKey(start);
  const [found] = useState(scenario.drafts?.[key]);
  const [form, setForm] = useState(() => found
    ?? (start === null ? begun(EMPTY, emptyDecision()) : "own" in start ? begun(EMPTY, start.own) : begun(start.copy.id, copyOf(start.copy))));
  const { from, opened, draft } = form;
  const setDraft = (next: Draft) => { setForm({ ...form, draft: next }); };
  useEffect(() => { setScenario((now) => withDraft(now, key, form.draft === form.opened ? null : form)); }, [setScenario, key, form]);
  const [losing, setLosing] = useState<(() => void) | null>(null); // what waits for an answer: it replaces what is typed
  const [reading, setReading] = useState(false);
  const [wrongFile, setWrongFile] = useState<Problem | null>(null);
  const before = takenBefore(draft, others.map(({ written }) => written)).map((id) => scenario.ownDecisions.find((own) => own.id === id) as Draft | undefined ?? id);
  const { read, problem, checking } = useCheck(draft, before);

  /** Replace what is typed, after a question if there is anything. */
  const replace = (action: () => void) => {
    if (draft === opened) action();
    else setLosing(() => action);
  };
  function startFrom(next: string) {
    setWrongFile(null);
    const copied = known.find(({ id }) => id === next);
    if (next === FILE) setForm({ ...form, from: FILE });
    else replace(() => { setForm(begun(next, copied ? copyOf(copied) : emptyDecision())); });
  }
  async function open(file: File) {
    setReading(true);
    setWrongFile(null);
    try {
      const inFile = readFile(await file.text());
      if (inFile) {
        const { written } = await checkDecision(inFile);
        // The same decision can come back from its file: it is then a copy
        const taken = !("id" in inFile) || [...decisions, ...scenario.ownDecisions].some(({ id }) => id === written.id);
        setForm(begun(FILE, { ...(written as Draft), id: taken ? newId() : written.id }));
      } else setWrongFile({ what: both(() => t.editor.notRead), why: both(() => t.editor.notAFile), fix: both(() => t.editor.seeOne) });
    } catch (error) {
      setWrongFile(describeError(error, both(() => t.editor.notRead)));
    } finally {
      setReading(false);
    }
  }
  /** The refusal, beside the field that it is about. */
  const at = (...places: string[]) => (problem?.where && places.some((place) => problem.where === place || problem.where!.startsWith(`${place}.`)) ? problem : null);
  const valueAt = (name: string | null) => `values.${draft.values.findIndex((value) => value.name === name)}`;
  const Refusal = ({ of }: { of: Problem | null }) => (of ? <p role="alert" className="text-red-600">{say(of.why)}. {say(of.fix)}.</p> : null);

  const fields = (name: string, label: string, more: { signed?: boolean } = {}) => {
    const value = draft.values.find((one) => one.name === name);
    return value ? (
      <>
        <ValueFields draft={draft} value={value} columns={ofPopulation} label={label} opened={opened.values.find((one) => one.name === name)} onChange={setDraft} {...more} />
        <Refusal of={at(valueAt(name))} />
      </>
    ) : null;
  };

  // The columns are those of the population chosen, or else of the first one that can take the decision copied or changed
  const possibleWith = known.find(({ id }) => id === (start && "own" in start ? start.own.id : from))?.populations ?? (scenario.populationId ? [] : known.flatMap((one) => one.populations));
  const described = possibleWith.includes(scenario.populationId) ? scenario.populationId : possibleWith[0] ?? scenario.populationId;
  const another = scenario.populationId && described !== scenario.populationId ? populations.find(({ id }) => id === described) : undefined;
  const ofPopulation = columnsOf(useAboutPopulation(described, getGroupColumns));
  const columns = [...filledBy(others), ...ofPopulation];
  const own = ownColumns(draft);
  const options = draft.options ?? [];
  const inOptions = new Set(options.flatMap((option) => FIELDS.flatMap((field) => behind(option[field]) ?? [])));
  const reaction = behind(draft.sales_if_10_percent_cheaper) ?? behind(draft.sensitivity);
  const rest = draft.values.filter(({ name }) => !inOptions.has(name) && name !== reaction);
  const possible = read ? populations.filter(({ id }) => read.populations.includes(id)).map(({ name }) => say(name)) : [];
  const where = problem?.where ?? "";
  const shownBeside = ["name", "who", "values"].some((place) => where.startsWith(place)) || (where.startsWith("options") && options.length > 0);

  return (
    <Dialog form title={t.editor.title} onClose={onClose} className="max-w-3xl">
      <fieldset disabled={reading} aria-busy={reading} className="min-w-0 space-y-5 text-xs text-slate-700">
        {start === null ? (
          <div className="flex flex-wrap items-center gap-2">
            <label htmlFor="editor-start" className="font-medium">{t.editor.startFrom}</label>
            <Select id="editor-start" className="h-7 w-auto text-xs" value={from} onChange={(event) => { startFrom(event.target.value); }}>
              <option value={EMPTY}>{t.editor.empty}</option>
              {known.map(({ id, name }) => <option key={id} value={id}>{t.editor.copyOf(say(name))}</option>)}
              <option value={FILE}>{t.editor.import}</option>
            </Select>
            {from === FILE ? (
              <input type="file" accept=".json,application/json" aria-label={t.editor.import} onChange={({ target }) => {
                const file = target.files?.[0];
                if (file) replace(() => void open(file));
                target.value = ""; // the same file can be sent again, once corrected
              }} />
            ) : null}
            {wrongFile ? <ErrorAlert {...wrongFile} why={both(() => `${say(wrongFile.why)}${placeIn(wrongFile.where)}`)} className="w-full" /> : null}
          </div>
        ) : null}
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-slate-600">
          <p>{form === found ? t.editor.found : t.editor.remembered}</p>
          <button type="button" className="text-blue-700 underline disabled:text-slate-500 disabled:no-underline" disabled={draft === opened}
            onClick={() => { replace(() => { setForm(begun(from, opened)); }); }}>{t.editor.startAgain}</button>
        </div>
        {losing ? <Question text={t.editor.replace} label={t.editor.replace} yes={t.editor.replaceIt} onKeep={() => { setLosing(null); }} onYes={() => { setLosing(null); losing(); }} /> : null}

        <label className="block space-y-1 font-medium">
          {t.editor.name}
          <Input data-first value={say(draft.name)} onChange={(event) => { setDraft({ ...draft, name: event.target.value }); }} />
        </label>
        <Refusal of={at("name")} />

        <Section title={t.editor.whoChooses}>
          {another ? <p className="text-amber-800">{t.editor.ofAnother(say(another.name))}</p> : null}
          <Conditions condition={draft.who} columns={columns} own={own} label={t.editor.whoChooses} empty={t.editor.everybody} onChange={(who = {}) => { setDraft({ ...draft, who }); }} />
          {own.some((column) => column in (draft.who ?? {})) ? <p className="text-slate-600">{t.editor.once}</p> : null}
          <Refusal of={at("who")} />
        </Section>

        <Section title={t.editor.options}>
          {options.map((option, i) => {
            const name = say(option.name);
            return (
              <fieldset key={option.id} className="min-w-0 space-y-2 rounded border border-slate-200 p-3">
                <legend className="sr-only">{name}</legend>
                <div className="flex items-center gap-2">
                  <Input aria-label={t.editor.optionName} className="h-7 text-xs font-medium" value={name} onChange={(event) => { setDraft(withNamedOption(draft, i, event.target.value)); }} />
                  {options.length > 2 ? (
                    <Button variant="ghost" size="sm" aria-label={t.editor.removeOption(name)} onClick={() => { setDraft(withoutOption(draft, i)); }}>
                      <Trash2 className="h-3.5 w-3.5 text-red-600" />
                    </Button>
                  ) : null}
                </div>
                {option.share === undefined ? <p>{t.editor.rest}</p> : null}
                {FIELDS.map((field) => {
                  const value = behind(option[field]);
                  const label = FIELD_NAMES[field]();
                  return value ? (
                    <div key={field}>
                      {fields(value, label, { signed: field === "bill" })}
                      {field === "aid" && aidAbovePrice(draft, option) ? <p role="alert" className="text-amber-800">{t.editor.aidAbovePrice}</p> : null}
                    </div>
                  ) : option[field] === undefined && field !== "share" ? (
                    <button key={field} type="button" className="mr-4 inline-flex items-center gap-1 text-blue-700 underline"
                      aria-label={t.editor.ofOption(label, name)} onClick={() => { setDraft(withField(draft, i, field)); }}>
                      <Plus className="h-3 w-3" aria-hidden />{label}
                    </button>
                  ) : null;
                })}
                {(columns.length > 0 && option.share !== undefined) || option.only_if ? (
                  <div className="grid grid-cols-1 gap-x-3 gap-y-1 sm:grid-cols-[12rem_minmax(0,1fr)]">
                    <p className="pt-1 font-medium text-slate-900">{t.editor.onlyFor}</p>
                    <Conditions condition={option.only_if} columns={columns} own={own} label={name} empty={t.editor.allWhoChoose}
                      onChange={(only_if) => { setDraft({ ...draft, options: options.map((other) => (other === option ? { ...option, only_if } : other)) }); }} />
                    {option.only_if && option.share !== undefined ? <p className="text-slate-600 sm:col-start-2">{t.editor.shareOfAll}</p> : null}
                  </div>
                ) : null}
                <Refusal of={at(`options.${i}`)} />
              </fieldset>
            );
          })}
          {draft.options ? (
            <Button size="sm" variant="outline" onClick={() => { setDraft(withOption(draft)); }}><Plus className="h-3.5 w-3.5" /> {t.editor.addOption}</Button>
          ) : null}
        </Section>

        {reaction ? (
          <Section title={t.editor.reaction}>
            <p className="text-slate-600">{t.editor.reactionText}</p>
            {fields(reaction, say(draft.values.find(({ name }) => name === reaction)?.label ?? ""), { signed: draft.sensitivity !== undefined })}
          </Section>
        ) : null}

        {rest.length > 0 ? (
          <details open={rest.some(({ name }) => at(valueAt(name))) || rest.length < 4}>
            <summary className="cursor-pointer font-medium text-slate-900">{t.editor.others(rest.length)}</summary>
            <div className="mt-2 space-y-3">{rest.map(({ name, label }) => <div key={name}>{fields(name, say(label), { signed: true })}</div>)}</div>
          </details>
        ) : null}

        <p className="text-slate-600">{t.editor.advanced}</p>
        {problem && !shownBeside ? <ErrorAlert {...problem} /> : null}
        <div className="flex flex-wrap items-center gap-3 border-t border-slate-200 pt-3">
          <Button disabled={!read} onClick={() => { setScenario((now) => withDraft(now, key, null)); onKeep(sent(draft)); }}>{t.editor.keep}</Button>
          <p role="status" className={read && possible.length === 0 ? "text-amber-800" : "text-slate-600"}>
            {!isComplete(draft) ? t.editor.incomplete : checking ? t.editor.checking : read ? (possible.length > 0 ? t.editor.readyWith(possible.join(", ")) : t.editor.nowhere) : null}
          </p>
        </div>
      </fieldset>
    </Dialog>
  );
}

/** " (options, no. 2, price)" from "options.1.price": where a mistake is in a file. */
const placeIn = (where = ""): string =>
  (where ? ` (${where.split(".").map((part) => (/^\d+$/.test(part) ? t.editor.nth(Number(part) + 1) : part)).join(", ")})` : "");

const FIELD_NAMES: Record<Field, () => string> = {
  share: () => t.editor.share, price: () => t.editor.priceOf, aid: () => t.editor.aidOf, bill: () => t.editor.billOf,
};

const Section = ({ title, children }: { title: string; children: ReactNode }) => (
  <section aria-label={title} className="space-y-2">
    <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
    {children}
  </section>
);

/** One value: its number or numbers, where it comes from, and its lowest and highest when it is the same for all. */
function ValueFields({ draft, value, columns, opened, label, signed, onChange }: {
  draft: Draft;
  columns: Column[];
  value: WrittenValue;
  opened: WrittenValue | undefined;
  label: string;
  signed?: boolean;
  onChange: (draft: Draft) => void;
}) {
  const { name, by = "", percent_of = null } = value;
  const both = typeof value.unit === "string" ? { en: value.unit, fr: value.unit } : value.unit;
  const parameter = { ...value, unit: both } as unknown as InvestmentParameter;
  const single = value.value === null || typeof value.value === "number";
  const end = (which: End, title: string) => (
    <NumberInput label={t.editor.range(label, title)} optional signed={signed} className="w-16" value={rangeEnd(draft, name, which)}
      onChange={(number) => { onChange(withRangeEnd(draft, name, which, number)); }} />
  );
  return (
    <div className="grid grid-cols-1 gap-x-3 gap-y-1 sm:grid-cols-[12rem_minmax(0,1fr)]">
      <p className="pt-1 font-medium text-slate-900">{label}</p>
      <div className="space-y-1">
        <div className="flex flex-wrap items-start gap-x-4 gap-y-1">
          <ValueInput label={label} parameter={parameter} amount={{ value: value.value, by, percent_of }} decision={{ classes: {}, words: draft.words as Decision["words"] ?? {} }} columns={columns} signed={signed}
            onChange={(amount) => {
              // The source of the old number does not hold for the new one
              const source = value.source === opened?.source && say(value.source) !== t.editor.noSource ? "" : value.source;
              onChange(withValue(draft, name, { value: amount.value, source, by: amount.by || undefined }));
            }} />
          {single ? (
            <span className="flex flex-wrap items-center gap-1 text-slate-600">
              {t.editor.rangeFrom} {end("low", t.editor.lowest)} {t.editor.rangeTo} {end("high", t.editor.highest)}
            </span>
          ) : null}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Input aria-label={t.editor.sourceOf(label)} placeholder={t.editor.source} aria-invalid={say(value.source) === ""} value={say(value.source)}
            className={cn("h-7 min-w-40 flex-1 text-xs", say(value.source) === "" && "border-red-400")}
            onChange={(event) => { onChange(withValue(draft, name, { source: event.target.value })); }} />
          {say(value.source) === "" ? (
            <button type="button" className="text-blue-700 underline" onClick={(event) => {
              event.currentTarget.parentElement?.querySelector("input")?.focus(); // this button goes away
              onChange(withValue(draft, name, { source: t.editor.noSource }));
            }}>{t.editor.noSource}</button>
          ) : null}
        </div>
        {say(value.source) === t.editor.noSource && single && value.value && (["low", "high"] as const).some((which) => rangeEnd(draft, name, which) === undefined) ? (
          <p className="text-amber-800">{t.editor.giveRange}</p>
        ) : null}
      </div>
    </div>
  );
}
