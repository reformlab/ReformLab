// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What the server says of the population chosen. */

import { useEffect, useState } from "react";

/** The answer to `ask` for a population, or null while it is unknown. `ask` is a function of `@/api`. */
export function useAboutPopulation<Answer>(
  populationId: string,
  ask: (populationId: string) => Promise<Answer>,
): Answer | null {
  const [known, setKnown] = useState<{ populationId: string; answer: Answer } | null>(null);

  useEffect(() => {
    let current = true;
    if (populationId) {
      ask(populationId)
        .then((answer) => { if (current) setKnown({ populationId, answer }); })
        .catch(() => { /* loaded without a click: the choices stay closed, without a toast */ });
    }
    return () => { current = false; };
  }, [populationId, ask]);

  return known?.populationId === populationId ? known.answer : null;
}
