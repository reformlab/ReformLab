// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * The middle of the page. Each step, run or population opened starts at its top, and has the focus when the button that
 * opened it is gone.
 */

import { type ReactNode, useLayoutEffect, useRef } from "react";

import { useAppState } from "@/contexts/AppContext";

export function MainContent({ children }: { children: ReactNode }) {
  const { stage, detail } = useAppState();
  const scrolled = useRef<HTMLDivElement>(null);
  // Before the screen brings one of its parts into view
  useLayoutEffect(() => {
    if (scrolled.current) scrolled.current.scrollTop = 0;
    if (document.activeElement === document.body) scrolled.current?.focus({ preventScroll: true });
  }, [stage, detail]);
  return (
    <main className="h-full min-w-0 bg-white">
      {/* relative: words for screen readers only, far down, would make the page itself scroll */}
      <div ref={scrolled} tabIndex={-1} className="relative h-full overflow-auto p-3 outline-none">{children}</div>
    </main>
  );
}
