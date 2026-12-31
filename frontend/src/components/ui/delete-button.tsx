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
import { Question } from "@/components/ui/question";
import { t } from "@/language";

interface DeleteButtonProps {
  /** What is deleted. */
  name: string;
  /** Whether it is on the server, where the others lose it too. */
  shared?: boolean;
  /** What else goes with it, in the question. */
  question?: string;
  onDelete: () => void;
}

export function DeleteButton({ name, shared = false, question = shared ? t.deletion.forEveryone : t.deletion.question, onDelete }: DeleteButtonProps) {
  const [state, setState] = useState<"none" | "asked" | "refused">("none");
  if (state !== "asked") {
    return (
      <Button
        variant="ghost"
        size="sm"
        autoFocus={state === "refused"}
        aria-label={t.deletion.of(name)}
        title={t.delete}
        onClick={() => { setState("asked"); }}
      >
        <Trash2 className="h-3.5 w-3.5 text-red-600" />
      </Button>
    );
  }
  return (
    <Question
      text={question}
      label={t.deletion.of(name)}
      yes={t.delete}
      onKeep={() => { setState("refused"); }}
      onYes={(event) => {
        event.currentTarget.closest<HTMLElement>("[tabindex]")?.focus();
        setState("none");
        onDelete();
      }}
    />
  );
}
