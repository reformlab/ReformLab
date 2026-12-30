// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Deletes something saved, after a question asked in the place of the button. */

import { useState } from "react";
import { Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";

interface DeleteButtonProps {
  /** What is deleted. */
  name: string;
  /** Whether it is on the server, where the others lose it too. */
  shared?: boolean;
  onDelete: () => void;
}

export function DeleteButton({ name, shared = false, onDelete }: DeleteButtonProps) {
  const [asking, setAsking] = useState(false);
  if (!asking) {
    return (
      <Button variant="ghost" size="sm" aria-label={`Delete ${name}`} title="Delete" onClick={() => { setAsking(true); }}>
        <Trash2 className="h-3.5 w-3.5 text-red-600" />
      </Button>
    );
  }
  return (
    <div role="group" aria-label={`Delete ${name}?`} className="flex shrink-0 items-center gap-1 pr-1 text-xs text-slate-700">
      {shared ? "Delete for everyone?" : "Delete?"}
      <Button autoFocus size="sm" onClick={() => { setAsking(false); }}>Keep</Button>
      <Button size="sm" variant="destructive" onClick={() => { setAsking(false); onDelete(); }}>Delete</Button>
    </div>
  );
}
