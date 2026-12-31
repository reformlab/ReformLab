// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The first page: what the tool does, and two ways in. */

import { ArrowRight, Play } from "lucide-react";

import { Button } from "@/components/ui/button";
import { useAppState } from "@/contexts/AppContext";
import { t } from "@/language";
import { exampleScenario, newScenario } from "@/utils/scenario";

export function WelcomeScreen() {
  const { replace, setScenario, navigateTo } = useAppState();
  return (
    <section className="mx-auto flex max-w-xl flex-col gap-6 px-4 py-16">
      <h1 className="text-xl font-semibold leading-snug text-slate-900">
        {t.welcome.title}
      </h1>
      <div className="space-y-2">
        <Button
          size="lg"
          onClick={() => { replace(["policies", "decisions"], () => { setScenario(exampleScenario()); navigateTo("run"); }); }}
        >
          <Play className="h-4 w-4" /> {t.tryExample}
        </Button>
        <p className="text-sm text-slate-600">{t.welcome.example(t.example.name)}</p>
      </div>
      <div className="space-y-2">
        <Button
          size="lg"
          variant="outline"
          onClick={() => { replace(["policies", "decisions"], () => { setScenario(newScenario()); navigateTo("policies"); }); }}
        >
          {t.welcome.start} <ArrowRight className="h-4 w-4" />
        </Button>
        <p className="text-sm text-slate-600">{t.welcome.startText}</p>
      </div>
    </section>
  );
}
