// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** The sets of policies saved on the server, which everyone who can open this ReformLab shares. */

import { useState, type FormEvent } from "react";
import { toast } from "sonner";

import { createPortfolio, deletePortfolio, updatePortfolio } from "@/api/portfolios";
import { ErrorAlert } from "@/components/simulation/ErrorAlert";
import { Button } from "@/components/ui/button";
import { DeleteButton } from "@/components/ui/delete-button";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { useAppState } from "@/contexts/AppContext";
import { describeError, type ErrorState, toastError } from "@/utils/errors";
import { policiesRequest } from "@/utils/policies";

const MAX_NAME = 60; // The server refuses more

export function SavePolicySet({ onClose }: { onClose: () => void }) {
  const { scenario: { policies, savedSet }, setScenario, refetchPolicySets } = useAppState();
  const suggestion = policies.map((policy) => policy.name).join(" + ");
  const [name, setName] = useState(savedSet?.name ?? (suggestion.length <= MAX_NAME ? suggestion : ""));
  const [description, setDescription] = useState(savedSet?.description ?? "");
  const [saving, setSaving] = useState(false);
  const [problem, setProblem] = useState<ErrorState | null>(null);
  const update = name.trim() === savedSet?.name;

  async function save(event: FormEvent) {
    event.preventDefault();
    const set = { name: name.trim(), description: description.trim() };
    setSaving(true);
    setProblem(null);
    try {
      const content = { description: set.description, policies: policiesRequest(policies) };
      await (update ? updatePortfolio(set.name, content) : createPortfolio(set.name, content));
      // Policies changed in the meantime are not in the set: they stay unsaved
      setScenario((now) => (now.policies === policies ? { ...now, savedSet: set, policiesChanged: false } : now));
      void refetchPolicySets();
      toast.success(`"${set.name}" is saved`);
      onClose();
    } catch (error) {
      setProblem(describeError(error, "The policies were not saved"));
    } finally {
      setSaving(false);
    }
  }

  return (
    <Dialog title="Save these policies" onClose={onClose} busy={saving}>
      <form onSubmit={(event) => void save(event)} className="space-y-3 text-xs">
        <label className="block space-y-1 font-medium text-slate-700">
          Name
          <Input autoFocus value={name} maxLength={MAX_NAME} onChange={(event) => { setName(event.target.value); }} />
        </label>
        <label className="block space-y-1 font-medium text-slate-700">
          Description, if useful
          <Input value={description} onChange={(event) => { setDescription(event.target.value); }} />
        </label>
        <p className="text-slate-600">
          {update
            ? `This replaces "${savedSet?.name}" for everyone who can open this ReformLab.`
            : "Everyone who can open this ReformLab sees the policies you save."}
        </p>
        {problem ? <ErrorAlert {...problem} /> : null}
        <div className="flex justify-end">
          <Button type="submit" size="sm" disabled={saving || !name.trim()}>
            {saving ? "Saving…" : update ? "Save the changes" : "Save"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

export function OpenPolicySet({ onOpen, onClose }: { onOpen: (name: string) => void; onClose: () => void }) {
  const { policySets, refetchPolicySets, setScenario } = useAppState();

  async function remove(name: string) {
    try {
      await deletePortfolio(name);
      // Step 1 may still show its policies: from now on they are saved nowhere
      setScenario((now) => (now.savedSet?.name === name ? { ...now, savedSet: null, policiesChanged: true } : now));
      void refetchPolicySets();
    } catch (error) {
      toastError(error, `"${name}" was not deleted`);
    }
  }

  return (
    <Dialog title="Open saved policies" onClose={onClose}>
      {policySets.length === 0 ? <p className="text-sm text-slate-600">Nothing is saved yet.</p> : null}
      <ul className="space-y-1.5">
        {policySets.map(({ name, description, policy_count: count }) => (
          <li key={name} className="flex items-center gap-1 rounded border border-slate-200">
            <button type="button" className="min-w-0 flex-1 p-2 text-left hover:bg-slate-50" onClick={() => { onOpen(name); }}>
              <span className="block truncate text-sm text-slate-900">{name}</span>
              <span className="block truncate text-xs text-slate-600">
                {count} {count === 1 ? "policy" : "policies"}{description ? ` · ${description}` : ""}
              </span>
            </button>
            <DeleteButton shared name={name} onDelete={() => void remove(name)} />
          </li>
        ))}
      </ul>
    </Dialog>
  );
}
