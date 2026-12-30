// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The first page: what the tool does, and two ways in. */

import { ArrowRight, Play } from "lucide-react";

import { Button } from "@/components/ui/button";
import { useAppState } from "@/contexts/AppContext";
import { EXAMPLE_NAME } from "@/data/example";
import { exampleScenario, newScenario } from "@/utils/scenario";

export function WelcomeScreen() {
  const { replacePolicies, setScenario, navigateTo } = useAppState();
  return (
    <section className="mx-auto flex max-w-xl flex-col gap-6 px-4 py-16">
      <h1 className="text-xl font-semibold leading-snug text-slate-900">
        ReformLab estimates who pays for a carbon tax among French households, who gains, and how sure these figures are.
      </h1>
      <div className="space-y-2">
        <Button
          size="lg"
          onClick={() => { replacePolicies(() => { setScenario(exampleScenario()); navigateTo("run"); }); }}
        >
          <Play className="h-4 w-4" /> Try the example
        </Button>
        <p className="text-sm text-slate-600">{EXAMPLE_NAME}. Everything is chosen: you only have to run it.</p>
      </div>
      <div className="space-y-2">
        <Button
          size="lg"
          variant="outline"
          onClick={() => { replacePolicies(() => { setScenario(newScenario()); navigateTo("policies"); }); }}
        >
          Start with my own policy <ArrowRight className="h-4 w-4" />
        </Button>
        <p className="text-sm text-slate-600">Choose a tax and its rate, then the households, then run it.</p>
      </div>
    </section>
  );
}
