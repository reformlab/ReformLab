// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The brand, which leads to the first page, the scenario in progress and the links to the outside. */

import { useState } from "react";
import { BookOpen, ChevronDown, Github } from "lucide-react";

import { ReplacePoliciesDialog, ScenariosDialog } from "@/components/scenario/ScenariosDialog";
import { useAppState } from "@/contexts/AppContext";
import { scenarioTitle } from "@/utils/scenario";

const LINKS = [
  { href: "https://docs.reform-lab.eu", label: "Documentation", Icon: BookOpen },
  { href: "https://github.com/reformlab/reformlab", label: "Source code on GitHub", Icon: Github },
];

export function TopBar() {
  const { scenario, serverReachable } = useAppState();
  const [scenariosOpen, setScenariosOpen] = useState(false);

  return (
    <header className="flex h-12 shrink-0 items-center gap-4 border-b border-slate-200 bg-white px-4">
      <a href="#" aria-label="ReformLab, first page" className="flex shrink-0 items-center gap-2">
        <img src="/logo.svg" alt="" className="h-6 w-auto" />
        <span className="text-sm font-semibold text-slate-700">ReformLab</span>
      </a>
      <button
        type="button"
        aria-label="Scenarios"
        className="flex min-w-0 items-center gap-1 rounded border border-slate-200 px-2 py-1 text-sm text-slate-700 hover:bg-slate-50"
        onClick={() => { setScenariosOpen(true); }}
      >
        <span className="truncate">{scenarioTitle(scenario) || "New scenario"}</span>
        <ChevronDown className="h-3.5 w-3.5 shrink-0" />
      </button>

      <div className="ml-auto flex shrink-0 items-center gap-3">
        {serverReachable ? null : (
          <p role="alert" className="text-xs font-medium text-amber-700">The server does not answer: nothing can be run or saved.</p>
        )}
        {LINKS.map(({ href, label, Icon }) => (
          <a
            key={href}
            href={href}
            target="_blank"
            rel="noopener noreferrer"
            aria-label={label}
            title={label}
            className="hidden text-slate-500 hover:text-slate-700 md:block"
          >
            <Icon className="h-4 w-4" />
          </a>
        ))}
      </div>

      {scenariosOpen ? <ScenariosDialog onClose={() => { setScenariosOpen(false); }} /> : null}
      <ReplacePoliciesDialog />
    </header>
  );
}
