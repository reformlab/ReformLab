// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What the options of a decision cost today, and with the policies of the scenario. */

import { useEffect, useState } from "react";

import { compareOptions } from "@/api/decisions";
import type { Decision, Offer } from "@/api/types";
import { useAppState } from "@/contexts/AppContext";
import { changesOf } from "@/utils/policies";
import { decisionOf, isAid } from "@/utils/decisions";
import { runRequest, whatValuesLack } from "@/utils/scenario";

const TYPING_MS = 500;

interface Offers {
  /** The last ones known: they stay while the user types. */
  offers: Offer[];
  /** The population that they are for: the one chosen, or else the first that can take the decision. */
  populationId: string;
}

export function useOffers(decision: Decision): Offers {
  const { scenario, templates, decisions } = useAppState();
  const [offers, setOffers] = useState<Offer[]>([]);
  const { policies, settings } = scenario;
  const populationId = decision.populations.includes(scenario.populationId) ? scenario.populationId : decision.populations[0] ?? "";

  // Only what is about this decision: another one may not be possible for this population
  const counted = policies.filter((policy) => (isAid(policy) ? decisionOf(policy) === decision.id && Object.keys(changesOf(policy)).length > 0 : true));
  const asked = populationId === "" || counted.some((policy) => whatValuesLack(policy, templates).length > 0) ? null : JSON.stringify(runRequest({
    ...scenario,
    populationId,
    policies: counted,
    settings: { ...settings, endYear: settings.startYear, compareWith: "current_law", decisions: [decision.id], keep: "households" },
  }, templates, decisions));

  useEffect(() => {
    if (asked === null) return undefined;
    let current = true;
    const timer = setTimeout(() => {
      compareOptions(JSON.parse(asked) as Parameters<typeof compareOptions>[0])
        .then((found) => { if (current) setOffers(found.filter((offer) => offer.decision === decision.id)); })
        .catch(() => { if (current) setOffers([]); }); // without a click: the figures are dashes, and the run says why
    }, TYPING_MS);
    return () => { current = false; clearTimeout(timer); };
  }, [asked, decision.id]);

  return { offers, populationId };
}
