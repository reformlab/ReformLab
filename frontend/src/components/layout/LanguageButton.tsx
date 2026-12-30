// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** "FR | EN": the language shown is in bold, and a click changes it. */

import { type Language, language, setLanguage, t } from "@/language";
import { cn } from "@/lib/utils";

const LANGUAGES: { code: Language; name: string }[] = [{ code: "fr", name: "Français" }, { code: "en", name: "English" }];

export function LanguageButton() {
  return (
    // Above the windows (z-50): a click outside would close them, and lose what is typed there
    <div role="group" aria-label={t.language} className="relative z-[60] flex shrink-0 divide-x divide-slate-300 text-xs">
      {LANGUAGES.map(({ code, name }) => (
        <button
          key={code}
          type="button"
          lang={code}
          aria-label={name}
          title={name}
          aria-pressed={language === code}
          className={cn("px-1.5 py-1 uppercase", language === code ? "font-semibold text-slate-900" : "text-slate-500 hover:text-slate-900")}
          onClick={() => { setLanguage(code); }}
        >
          {code}
        </button>
      ))}
    </div>
  );
}
