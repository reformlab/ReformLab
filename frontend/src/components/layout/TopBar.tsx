// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The brand, which leads to the first page, the scenario in progress and the links to the outside. */

import { useState } from "react";
import { BookOpen, ChevronDown, Github } from "lucide-react";

import { ReplacePoliciesDialog, ScenariosDialog } from "@/components/scenario/ScenariosDialog";
import { LanguageButton } from "@/components/layout/LanguageButton";
import { useAppState } from "@/contexts/AppContext";
import { t } from "@/language";
import { scenarioTitle } from "@/utils/scenario";

const LINKS = [
  { href: "https://docs.reform-lab.eu", name: "documentation", Icon: BookOpen },
  { href: "https://github.com/reformlab/reformlab", name: "sourceCode", Icon: Github },
] as const;

export function TopBar() {
  const { scenario, templates, serverReachable } = useAppState();
  const [scenariosOpen, setScenariosOpen] = useState(false);

  return (
    <header className="flex h-12 shrink-0 items-center gap-4 border-b border-slate-200 bg-white px-4">
      <a href="#" aria-label={t.top.firstPage} className="flex shrink-0 items-center gap-2">
        <img src="/logo.svg" alt="" className="h-6 w-auto" />
        <span className="text-sm font-semibold text-slate-700">ReformLab</span>
      </a>
      <button
        type="button"
        aria-label={t.scenarios.title}
        className="flex min-w-0 items-center gap-1 rounded border border-slate-200 px-2 py-1 text-sm text-slate-700 hover:bg-slate-50"
        onClick={() => { setScenariosOpen(true); }}
      >
        <span className="truncate">{scenarioTitle(scenario, templates) || t.scenarios.new}</span>
        <ChevronDown className="h-3.5 w-3.5 shrink-0" />
      </button>

      <div className="ml-auto flex shrink-0 items-center gap-3">
        {serverReachable ? null : (
          <p role="alert" className="text-xs font-medium text-amber-700">{t.top.noAnswer}</p>
        )}
        <LanguageButton />
        {LINKS.map(({ href, name, Icon }) => (
          <a
            key={href}
            href={href}
            target="_blank"
            rel="noopener noreferrer"
            aria-label={t.top[name]}
            title={t.top[name]}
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
