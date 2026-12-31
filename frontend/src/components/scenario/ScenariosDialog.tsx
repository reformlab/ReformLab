// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Everything about scenarios: name and save the one in progress, open another one, start again. */

import { useState, type FormEvent } from "react";
import { FilePlus, Play } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { DeleteButton } from "@/components/ui/delete-button";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { useAppState } from "@/contexts/AppContext";
import { say, t } from "@/language";
import type { Scenario } from "@/types/workspace";
import { listText, policiesText } from "@/utils/policies";
import { yearsText } from "@/utils/runs";
import { exampleScenario, keptTitle, newScenario, scenarioTitle } from "@/utils/scenario";

export function ScenariosDialog({ onClose }: { onClose: () => void }) {
  const { scenario, templates, setScenario, savedScenarios, saveScenarios, replace, navigateTo } = useAppState();
  const [name, setName] = useState(scenarioTitle(scenario, templates));
  const trimmed = name.trim();
  const taken = savedScenarios.some((saved) => say(saved.name) === trimmed);

  function save(event: FormEvent) {
    event.preventDefault();
    // The name proposed stays the one of the screen: it follows the language, and a change of the policies forgets it
    const named = { ...scenario, name: trimmed === scenarioTitle(scenario, templates) ? keptTitle(scenario, templates) : trimmed };
    if (!saveScenarios([named, ...savedScenarios.filter((saved) => say(saved.name) !== trimmed)])) {
      toast.error(t.scenarios.noRoom, { description: t.scenarios.makeRoom });
      return;
    }
    setScenario(named);
    toast.success(t.scenarios.isSaved(trimmed));
    onClose();
  }

  function open(next: Scenario, step: "policies" | "run") {
    onClose();
    replace(["policies", "decisions"], () => {
      setScenario(next);
      navigateTo(step);
    });
  }

  return (
    <Dialog title={t.scenarios.title} onClose={onClose}>
      <form onSubmit={save} className="space-y-1 text-xs">
        <label htmlFor="scenario-name" className="font-medium text-slate-700">{t.scenarios.name}</label>
        <div className="flex gap-2">
          <Input id="scenario-name" value={name} onChange={(event) => { setName(event.target.value); }} />
          <Button type="submit" size="sm" disabled={!trimmed || (scenario.policies.length === 0 && scenario.ownDecisions.length === 0)}>{taken ? t.scenarios.replace : t.save}</Button>
        </div>
        <p className="text-slate-600">{t.scenarios.what}</p>
      </form>

      {savedScenarios.length > 0 ? (
        <section className="space-y-1.5">
          <h3 className="text-xs font-medium text-slate-700">{t.scenarios.saved}</h3>
          <ul className="space-y-1.5">
            {savedScenarios.map((saved) => (
              <li key={say(saved.name)} className="flex flex-wrap items-center gap-1 rounded border border-slate-200">
                <button type="button" className="min-w-0 flex-1 p-2 text-left hover:bg-slate-50" onClick={() => { open(saved, "policies"); }}>
                  <span className="block sm:truncate text-sm text-slate-900">{say(saved.name)}</span>
                  <span className="block sm:truncate text-xs text-slate-600">
                    {[
                      yearsText(saved.settings.startYear, saved.settings.endYear),
                      policiesText(saved.policies, saved.settings, templates.filter(({ decision }) => decision)),
                      ...saved.ownDecisions.map((own) => say(own.name)),
                    ].filter(Boolean).join(" · ")}
                  </span>
                </button>
                <DeleteButton name={say(saved.name)} onDelete={() => { saveScenarios(savedScenarios.filter((other) => other !== saved)); }} />
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <div className="flex gap-2 border-t border-slate-200 pt-4">
        <Button variant="outline" size="sm" onClick={() => { open(newScenario(), "policies"); }}>
          <FilePlus className="h-3.5 w-3.5" /> {t.scenarios.new}
        </Button>
        <Button variant="outline" size="sm" onClick={() => { open(exampleScenario(), "run"); }}>
          <Play className="h-3.5 w-3.5" /> {t.tryExample}
        </Button>
      </div>
    </Dialog>
  );
}

/** Asked once, when what the user made is saved nowhere. */
export function ReplaceDialog() {
  const { replacing, setReplacing } = useAppState();
  if (!replacing) return null;
  const close = () => { setReplacing(null); };
  return (
    <Dialog title={t.scenarios.lose} onClose={close}>
      <p className="text-sm text-slate-700">{t.scenarios.loseText(listText(replacing.lost.map((made) => t.scenarios.made[made])))}</p>
      <div className="flex justify-end gap-2">
        <Button variant="destructive" size="sm" onClick={() => { close(); replacing.action(); }}>{t.scenarios.loseThem}</Button>
        <Button data-first size="sm" onClick={close}>{t.scenarios.keepThem}</Button>
      </div>
    </Dialog>
  );
}
