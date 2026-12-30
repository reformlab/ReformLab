// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Password prompt — full-screen auth gate with brand identity. */

import { useState } from "react";
import { ArrowRight, LockKeyhole } from "lucide-react";

import type { Problem } from "@/api/types";
import { LanguageButton } from "@/components/layout/LanguageButton";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { say, t } from "@/language";

interface PasswordPromptProps {
  onSubmit: (password: string) => Promise<Problem | null>;
  loading: boolean;
}

export function PasswordPrompt({ onSubmit, loading }: PasswordPromptProps) {
  const [password, setPassword] = useState("");
  const [problem, setProblem] = useState<Problem | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setProblem(null);
    const refusal = await onSubmit(password);
    if (refusal) {
      setProblem(refusal);
      setPassword("");
    }
  };

  return (
    <div className="relative flex min-h-screen flex-col items-center justify-center bg-white px-4">
      <div className="absolute right-4 top-3"><LanguageButton /></div>

      {/* Logo */}
      <img
        src="/logo.svg"
        alt=""
        className="h-16 w-auto"
        aria-hidden="true"
      />

      {/* Wordmark */}
      <h1 className="mt-5 text-2xl font-semibold text-slate-700" aria-label="ReformLab">
        Reform<span className="text-emerald-500">Lab</span>
      </h1>

      {/* Tagline */}
      <p className="mt-1.5 text-sm text-slate-500">
        {t.login.tagline}
      </p>

      {/* Auth card */}
      <div className="mt-10 w-full max-w-xs">
        <div className="flex items-center gap-2 text-xs text-slate-400">
          <LockKeyhole className="h-3.5 w-3.5" />
          <span>{t.login.shared}</span>
        </div>

        <form onSubmit={handleSubmit} className="mt-3 space-y-3">
          <label htmlFor="password" className="sr-only">{t.login.password}</label>
          <Input
            id="password"
            type="password"
            placeholder={t.login.enterPassword}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoFocus
            disabled={loading}
            className="h-11"
            aria-describedby={problem ? "password-error" : undefined}
          />
          {problem ? (
            <p id="password-error" className="text-sm text-red-600" role="alert">
              {[problem.what, problem.why, problem.fix].map((words) => `${say(words)}.`).join(" ")}
            </p>
          ) : null}
          <Button
            type="submit"
            className="h-11 w-full gap-2"
            disabled={loading || !password}
          >
            {loading ? t.login.checking : (
              <>
                {t.login.enter}
                <ArrowRight className="h-4 w-4" />
              </>
            )}
          </Button>
        </form>
      </div>

      {/* Footer */}
      <p className="mt-16 text-xs text-slate-300">
        {t.login.footer}
      </p>
    </div>
  );
}
