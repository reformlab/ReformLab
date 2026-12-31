// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * A question before something is lost, on its own line. The focus goes to the answer that keeps it, then back to where
 * it was.
 */

import { type MouseEvent, useLayoutEffect, useRef } from "react";

import { Button } from "@/components/ui/button";
import { t } from "@/language";

interface QuestionProps {
  text: string;
  /** What it is about, for someone who does not see where it is. */
  label: string;
  /** The word on the button that loses it. */
  yes: string;
  onYes: (event: MouseEvent) => void;
  onKeep: () => void;
}

export function Question({ text, label, yes, onYes, onKeep }: QuestionProps) {
  const answers = useRef<HTMLDivElement>(null);
  // Before the `autoFocus` of what takes the place of the question
  useLayoutEffect(() => {
    const before = document.activeElement;
    answers.current?.querySelector("button")?.focus();
    return () => { if (before instanceof HTMLElement) before.focus(); };
  }, []);
  return (
    <div ref={answers} role="group" aria-label={label} className="flex w-full items-center justify-end gap-1 p-1 text-xs text-slate-700">
      {text}
      <Button size="sm" onClick={onKeep}>{t.deletion.keep}</Button>
      <Button size="sm" variant="destructive" onClick={onYes}>{yes}</Button>
    </div>
  );
}
