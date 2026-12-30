// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Everything about scenarios: name and save the one in progress, open another one, start again. */

import { useState, type FormEvent } from "react";
import { FilePlus, Play, Trash2 } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { useAppState } from "@/contexts/AppContext";
import type { Scenario } from "@/types/workspace";
import { policiesText } from "@/utils/policies";
import { yearsText } from "@/utils/runs";
import { exampleScenario, newScenario, scenarioTitle } from "@/utils/scenario";

export function ScenariosDialog({ onClose }: { onClose: () => void }) {
  const { scenario, setScenario, savedScenarios, saveScenarios, replacePolicies, navigateTo } = useAppState();
  const [name, setName] = useState(scenarioTitle(scenario));
  const trimmed = name.trim();
  const taken = savedScenarios.some((saved) => saved.name === trimmed);

  function save(event: FormEvent) {
    event.preventDefault();
    const named = { ...scenario, name: trimmed };
    if (!saveScenarios([named, ...savedScenarios.filter((saved) => saved.name !== trimmed)])) {
      toast.error("The scenario was not saved: this browser has no room left", { description: "Delete a saved scenario, then try again" });
      return;
    }
    setScenario(named);
    toast.success(`"${trimmed}" is saved in this browser`);
    onClose();
  }

  function open(next: Scenario, step: "policies" | "run") {
    onClose();
    replacePolicies(() => {
      setScenario(next);
      navigateTo(step);
    });
  }

  return (
    <Dialog title="Scenarios" onClose={onClose}>
      <form onSubmit={save} className="space-y-1 text-xs">
        <label htmlFor="scenario-name" className="font-medium text-slate-700">Name of this scenario</label>
        <div className="flex gap-2">
          <Input id="scenario-name" value={name} onChange={(event) => { setName(event.target.value); }} />
          <Button type="submit" size="sm" disabled={!trimmed || scenario.policies.length === 0}>{taken ? "Replace" : "Save"}</Button>
        </div>
        <p className="text-slate-600">
          A scenario is the policies, the population and the choices of step 3. It is saved in this browser only.
        </p>
      </form>

      {savedScenarios.length > 0 ? (
        <section className="space-y-1.5">
          <h3 className="text-xs font-medium text-slate-700">Saved scenarios</h3>
          <ul className="space-y-1.5">
            {savedScenarios.map((saved) => (
              <li key={saved.name} className="flex items-center gap-1 rounded border border-slate-200">
                <button type="button" className="min-w-0 flex-1 p-2 text-left hover:bg-slate-50" onClick={() => { open(saved, "policies"); }}>
                  <span className="block truncate text-sm text-slate-900">{saved.name}</span>
                  <span className="block truncate text-xs text-slate-600">
                    {yearsText(saved.settings.startYear, saved.settings.endYear)} · {policiesText(saved.policies, saved.settings)}
                  </span>
                </button>
                <Button
                  variant="ghost"
                  size="sm"
                  aria-label={`Delete ${saved.name}`}
                  title="Delete"
                  onClick={() => { saveScenarios(savedScenarios.filter((other) => other !== saved)); }}
                >
                  <Trash2 className="h-3.5 w-3.5 text-red-600" />
                </Button>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <div className="flex gap-2 border-t border-slate-200 pt-4">
        <Button variant="outline" size="sm" onClick={() => { open(newScenario(), "policies"); }}>
          <FilePlus className="h-3.5 w-3.5" /> New scenario
        </Button>
        <Button variant="outline" size="sm" onClick={() => { open(exampleScenario(), "run"); }}>
          <Play className="h-3.5 w-3.5" /> Try the example
        </Button>
      </div>
    </Dialog>
  );
}

/** Asked once, when the policies on screen are saved nowhere. */
export function ReplacePoliciesDialog() {
  const { replacing, setReplacing } = useAppState();
  if (!replacing) return null;
  const close = () => { setReplacing(null); };
  return (
    <Dialog title="Lose the policies of step 1?" onClose={close}>
      <p className="text-sm text-slate-700">They are not saved: what you are opening takes their place.</p>
      <div className="flex justify-end gap-2">
        <Button variant="outline" size="sm" onClick={close}>Keep them</Button>
        <Button size="sm" onClick={() => { close(); replacing(); }}>Lose them and continue</Button>
      </div>
    </Dialog>
  );
}
