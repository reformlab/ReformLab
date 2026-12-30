// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The bottom of steps 1 and 2: where to go once something is chosen. */

import { ArrowRight } from "lucide-react";

import { Button } from "@/components/ui/button";
import { useAppState } from "@/contexts/AppContext";
import { t } from "@/language";
import type { StageKey } from "@/types/workspace";

export function NextStep({ to, missing }: { to: StageKey; missing: string | null }) {
  const { navigateTo } = useAppState();
  return (
    <div className="sticky -bottom-3 flex items-center justify-end gap-3 border-t border-slate-200 bg-white py-3">
      {missing ? <span className="text-xs text-slate-600">{missing}</span> : null}
      <Button disabled={missing !== null} onClick={() => { navigateTo(to); }}>
        {t.steps.next(t.steps.names[to])}
        <ArrowRight className="h-4 w-4" />
      </Button>
    </div>
  );
}
