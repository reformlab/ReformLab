// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { ChevronRight } from "lucide-react";
import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { t } from "@/language";
import { cn } from "@/lib/utils";

interface LeftPanelProps {
  collapsed: boolean;
  onToggle: () => void;
  children: ReactNode;
}

export function LeftPanel({ collapsed, onToggle, children }: LeftPanelProps) {
  return (
    <aside className="flex h-full min-w-0 flex-col border-r border-slate-200 bg-slate-50">
      <div className={cn("flex h-10 shrink-0 items-center border-b border-slate-200", collapsed ? "justify-center" : "justify-between px-3")}>
        {collapsed ? null : <p className="text-sm font-semibold text-slate-700">{t.steps.title}</p>}
        <Button variant="ghost" size="icon" onClick={onToggle} aria-label={collapsed ? t.steps.expandLeft : t.steps.collapseLeft}>
          <ChevronRight className={cn("h-4 w-4", !collapsed && "rotate-180")} />
        </Button>
      </div>
      <div className={cn("overflow-auto", collapsed ? "p-0.5" : "p-2")}>{children}</div>
    </aside>
  );
}
