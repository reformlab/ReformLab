// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * Beside the four steps: families that the user describes, what they receive and pay with the law in force and with a
 * changed one, and one curve. It needs no population, and the server keeps nothing.
 */

import { useEffect, useRef, useState } from "react";
import { Loader2, Play, Plus } from "lucide-react";

import { computeFamilies, type FamiliesForm, getFamiliesForm, VARIED, type Varied } from "@/api/families";
import type { Problem } from "@/api/types";
import { Chart } from "@/components/charts/Chart";
import { FamiliesTable } from "@/components/families/FamiliesTable";
import { FamilyForm } from "@/components/families/FamilyForm";
import { ErrorAlert } from "@/components/simulation/ErrorAlert";
import { ParametersForm } from "@/components/simulation/ParametersForm";
import { Button } from "@/components/ui/button";
import { Choose, CHOICES } from "@/components/ui/choose";
import { both, say, t } from "@/language";
import { describeError } from "@/utils/errors";
import { type Answered, askedIn, curveOf, curvesOf, DISPOSABLE, isComplete, MOST_FAMILIES, nameOf, newStudy, sameQuestion, type Study } from "@/utils/families";
import { formatCurrency, formatDate } from "@/utils/formatters";
import { loadFamilies, storeFamilies } from "@/utils/storage";

export function FamiliesScreen() {
  const [form, setForm] = useState<FamiliesForm | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  useEffect(() => {
    let current = true;
    getFamiliesForm().then(
      (found) => { if (current) setForm(found); },
      (error: unknown) => { if (current) setProblem(describeError(error, both(() => t.families.notLoaded))); },
    );
    return () => { current = false; };
  }, []);

  return (
    <div className="space-y-4">
      <h1 className="text-lg font-semibold text-slate-900">{t.families.title}</h1>
      {form ? <Families form={form} /> : problem ? <ErrorAlert {...problem} /> : <p className="text-sm text-slate-600">{t.families.loading}</p>}
    </div>
  );
}

function Families({ form }: { form: FamiliesForm }) {
  const [study, setStudy] = useState<Study>(() => loadFamilies() ?? newStudy(form.minimum_wage));
  const [computing, setComputing] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);
  useEffect(() => { storeFamilies(study); }, [study]);

  const { families, vary, found } = study;
  const results = useRef<HTMLDivElement>(null);
  const shown = useRef(found);
  useEffect(() => {
    if (found !== shown.current) results.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
    shown.current = found;
  }, [found]);
  const refusal = useRef<HTMLDivElement>(null);
  useEffect(() => { if (problem) refusal.current?.scrollIntoView({ block: "nearest", behavior: "smooth" }); }, [problem]);
  const asked = askedIn(study);
  const complete = isComplete(asked, form.parameters);
  const change = (part: Partial<Study>) => { setProblem(null); setStudy({ ...study, ...part }); };
  const compute = async () => {
    setComputing(true);
    setProblem(null);
    try {
      const next = { ...asked, found: { asked, answer: await computeFamilies(asked) } };
      storeFamilies(next); // someone who left the page in the meantime finds it again
      setStudy(next);
    } catch (error) {
      setProblem(describeError(error, both(() => t.families.notComputed)));
    } finally {
      setComputing(false);
    }
  };

  return (
    <>
      <p className="text-sm text-slate-700">
        {say(form.limits[0])}. {t.families.scale(formatDate(form.month))}. {t.families.minimumWage(formatCurrency(form.minimum_wage, { decimals: 2 }))}
      </p>
      {/* Closed while it computes: the answer is for the families shown */}
      <fieldset disabled={computing} className="grid min-w-0 items-start gap-4 md:grid-cols-2">
        {families.map((family, i) => (
          <FamilyForm
            key={i}
            rank={i + 1}
            family={family}
            onChange={(next) => { change({ families: families.map((one, place) => (place === i ? next : one)) }); }}
            onRemove={families.length > 1 ? () => { change({ families: families.filter((_, place) => place !== i) }); } : undefined}
          />
        ))}
        <div className="min-w-0 space-y-3">
          {families.length < MOST_FAMILIES ? (
            <Button variant="outline" size="sm" onClick={() => { change({ families: [...families, families[families.length - 1]] }); }}>
              <Plus className="h-3.5 w-3.5" aria-hidden />{t.families.add}
            </Button>
          ) : null}
          <LawForm form={form} changes={study.changes} onChange={(changes) => { change({ changes }); }} />
          <div className={CHOICES}>
            <Choose
              label={t.families.curve}
              value={vary ?? ""}
              options={[{ key: "", name: t.families.noCurve }, ...VARIED.map((key) => ({ key, name: t.families.vary[key] }))]}
              onChange={(next) => { change({ vary: (next || null) as Varied | null }); }}
            />
          </div>
          <Button onClick={() => { void compute(); }} disabled={!complete}>
            {computing ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : <Play className="h-4 w-4" aria-hidden />}
            {computing ? t.families.computing : t.families.compute}
          </Button>
          {complete ? null : <p className="text-xs text-red-600">{t.families.incomplete}</p>}
          {problem ? <div ref={refusal}><ErrorAlert {...problem} /></div> : null}
        </div>
      </fieldset>

      {found ? (
        <div ref={results} className="space-y-6">
          {sameQuestion(found.asked, asked) ? null : <p role="status" className="text-xs text-amber-800">{t.families.changedSince}</p>}
          {found.answer.remarks.map((remark) => (
            <p key={say(remark)} role="note" className="rounded border border-amber-300 bg-amber-50 p-2 text-xs text-amber-900">{say(remark)}.</p>
          ))}
          <FamiliesTable form={form} found={found} />
          <Curve form={form} found={found} />
        </div>
      ) : null}
      <details className="text-xs text-slate-700">
        <summary className="cursor-pointer font-medium">{t.families.limits}</summary>
        <ul className="mt-1 list-disc space-y-1 pl-4">{form.limits.slice(1).map((limit) => <li key={say(limit)}>{say(limit)}.</li>)}</ul>
      </details>
    </>
  );
}

/** The amounts of one benefit at a time, with those already changed. */
function LawForm({ form, changes, onChange }: { form: FamiliesForm; changes: Study["changes"]; onChange: (changes: Study["changes"]) => void }) {
  const [chosen, setChosen] = useState("");
  // By rank: the name of a benefit depends on the language
  const groups = [...new Set(form.parameters.map(({ group }) => say(group)))].map((name, i) => ({ key: String(i), name }));
  const group = groups.find(({ key }) => key === chosen)?.name;
  const shown = form.parameters.filter((parameter) => say(parameter.group) === group || parameter.name in changes);
  return (
    <section className="space-y-2 rounded-lg border border-slate-200 bg-white p-3">
      <h2 className="text-sm font-semibold text-slate-900">{t.families.changeLaw}</h2>
      <p className="text-xs text-slate-600">{t.families.changeLawText}</p>
      <Choose label={t.families.benefit} value={chosen} options={[{ key: "", name: t.families.choose }, ...groups]} onChange={setChosen} />
      {shown.length > 0 ? <ParametersForm parameters={shown} changes={changes} onChange={onChange} /> : null}
    </section>
  );
}

function Curve({ form, found }: { form: FamiliesForm; found: Answered }) {
  const [chosen, setChosen] = useState(DISPOSABLE);
  const { curve } = found.answer;
  if (!curve) return null;
  const names = curvesOf(form, curve);
  const shown = names.includes(chosen) ? chosen : DISPOSABLE;
  const chart = curveOf(form, found, shown);
  return chart ? (
    <section className="space-y-2">
      <div className={CHOICES}>
        <Choose label={t.families.show} value={shown} options={names.map((key) => ({ key, name: nameOf(form, key) }))} onChange={setChosen} />
      </div>
      <Chart {...chart} />
    </section>
  ) : null;
}
