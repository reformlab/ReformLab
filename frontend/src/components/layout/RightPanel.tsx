// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { ChevronRight, HelpCircle } from "lucide-react";
import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { t } from "@/language";
import { cn } from "@/lib/utils";

interface RightPanelProps {
  collapsed: boolean;
  onToggle: () => void;
  children: ReactNode;
}

export function RightPanel({ collapsed, onToggle, children }: RightPanelProps) {
  return (
    <aside className="flex h-full min-w-0 flex-col border-l border-slate-200 bg-slate-50">
      <div className={cn("flex h-10 shrink-0 items-center border-b border-slate-200", collapsed ? "justify-center" : "justify-between px-3")}>
        {collapsed ? null : <p className="text-sm font-semibold text-slate-700">{t.help.title}</p>}
        <Button variant="ghost" size="icon" onClick={onToggle} aria-label={collapsed ? t.steps.expandRight : t.steps.collapseRight}>
          {collapsed ? <HelpCircle className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
        </Button>
      </div>
      {collapsed ? null : <div className="overflow-auto p-3">{children}</div>}
    </aside>
  );
}
