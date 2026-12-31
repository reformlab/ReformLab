// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * A window above the screen. Escape, the cross and a click outside close it, except while it is `busy`. The focus goes
 * to what has `data-first`, or to the window itself, then back to what opened it. `autoFocus` would come too early: the
 * window that this one replaces has not given the focus back yet.
 */

import { useEffect, useId, useRef, type ReactNode } from "react";
import { X } from "lucide-react";

import { t } from "@/language";
import { cn } from "@/lib/utils";

interface DialogProps {
  title: string;
  onClose: () => void;
  busy?: boolean;
  /** For a window where a lot is typed: a click outside does not close it. */
  form?: boolean;
  className?: string;
  children: ReactNode;
}

export function Dialog({ title, onClose, busy = false, form = false, className, children }: DialogProps) {
  const titleId = useId();
  const windowRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const opener = document.activeElement;
    (windowRef.current?.querySelector<HTMLElement>("[data-first]") ?? windowRef.current)?.focus();
    return () => { if (opener instanceof HTMLElement) opener.focus(); };
  }, []);

  useEffect(() => {
    // On the document: Escape works even when the focus is on nothing, after a button was disabled
    const onKeyDown = (event: KeyboardEvent) => { if (event.key === "Escape" && !busy) onClose(); };
    document.addEventListener("keydown", onKeyDown);
    return () => { document.removeEventListener("keydown", onKeyDown); };
  }, [busy, onClose]);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-black/30" onClick={busy || form ? undefined : onClose} aria-hidden="true" />
      <div
        ref={windowRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        tabIndex={-1}
        className={cn(
          "relative z-10 flex max-h-[90vh] w-full max-w-md flex-col gap-4 overflow-y-auto rounded-lg border border-slate-200 bg-white p-6 shadow-lg outline-none",
          className,
        )}
      >
        <div className="flex items-center justify-between gap-3">
          <h2 id={titleId} className="text-base font-semibold text-slate-900">{title}</h2>
          <button
            type="button"
            onClick={onClose}
            disabled={busy}
            aria-label={t.close}
            className="rounded p-1 text-slate-500 hover:bg-slate-100 hover:text-slate-700"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}
