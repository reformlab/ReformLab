// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * Deletes something saved, after a question. The question has its own line, so that the name of what goes stays
 * readable: the parent is a flex box that wraps. Once it is answered, the focus stays there: on the button, or on the
 * parent with a `tabIndex` when what it deletes goes away.
 */

import { useState } from "react";
import { Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { t } from "@/language";

interface DeleteButtonProps {
  /** What is deleted. */
  name: string;
  /** Whether it is on the server, where the others lose it too. */
  shared?: boolean;
  onDelete: () => void;
}

export function DeleteButton({ name, shared = false, onDelete }: DeleteButtonProps) {
  const [question, setQuestion] = useState<"none" | "asked" | "refused">("none");
  if (question !== "asked") {
    return (
      <Button
        variant="ghost"
        size="sm"
        autoFocus={question === "refused"}
        aria-label={t.deletion.of(name)}
        title={t.delete}
        onClick={() => { setQuestion("asked"); }}
      >
        <Trash2 className="h-3.5 w-3.5 text-red-600" />
      </Button>
    );
  }
  return (
    <div role="group" aria-label={t.deletion.of(name)} className="flex w-full items-center justify-end gap-1 p-1 text-xs text-slate-700">
      {shared ? t.deletion.forEveryone : t.deletion.question}
      <Button autoFocus size="sm" onClick={() => { setQuestion("refused"); }}>{t.deletion.keep}</Button>
      <Button
        size="sm"
        variant="destructive"
        onClick={(event) => {
          event.currentTarget.closest<HTMLElement>("[tabindex]")?.focus();
          setQuestion("none");
          onDelete();
        }}
      >
        {t.delete}
      </Button>
    </div>
  );
}
