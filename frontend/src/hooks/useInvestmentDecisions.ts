// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What a population says of the cars and heating systems of its households. */

import { useEffect, useState } from "react";

import { getInvestmentDecisions } from "@/api/populations";
import type { InvestmentDecisions } from "@/api/types";

/** The description of a population, or null while it is unknown. */
export function useInvestmentDecisions(populationId: string): InvestmentDecisions | null {
  const [answer, setAnswer] = useState<{ populationId: string; description: InvestmentDecisions } | null>(null);

  useEffect(() => {
    let current = true;
    if (populationId) {
      getInvestmentDecisions(populationId)
        .then((description) => { if (current) setAnswer({ populationId, description }); })
        .catch(() => { /* loaded without a click: the choice stays off, without a toast */ });
    }
    return () => { current = false; };
  }, [populationId]);

  return answer?.populationId === populationId ? answer.description : null;
}
