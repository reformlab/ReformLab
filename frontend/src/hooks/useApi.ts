// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What the screens read from the server without a click. */

import { useCallback, useEffect, useState } from "react";

import { getPopulation, getPopulationCrosstab, getPopulationPreview, getPopulationProfile } from "@/api/populations";
import { checkDecision } from "@/api/decisions";
import type { CountOf, Decision, WrittenDecision } from "@/api/types";

/** A list of the server, empty until `refetch` is called. When it cannot be read, it stays as it was. */
export function useList<T>(load: () => Promise<T[]>) {
  const [items, setItems] = useState<T[]>([]);
  const [loading, setLoading] = useState(true);
  const refetch = useCallback(async () => {
    setLoading(true);
    try {
      setItems(await load());
    } catch {
      // Loaded without a click: no message
    } finally {
      setLoading(false);
    }
  }, [load]);
  return { items, loading, refetch };
}

/** The decisions that the user wrote, read by the server. One that it refuses is left out: its editor says why. */
export function useOwnDecisions(written: WrittenDecision[]): Decision[] {
  const [read, setRead] = useState<Decision[]>([]);
  useEffect(() => {
    let current = true;
    // Each can follow those before it
    Promise.allSettled(written.map((one, i) => checkDecision(one, written.slice(0, i)))).then((answers) => {
      if (current) setRead(answers.flatMap((answer) => (answer.status === "fulfilled" ? [answer.value] : [])));
    });
    return () => { current = false; };
  }, [written]);
  return read;
}

/** What the server says about one table. No data until it has answered, and none when it cannot. */
export interface Dataset<T> {
  data: T | null;
  loading: boolean;
  /** What prevented it, or null. */
  error: unknown;
}

/** Load a table each time its identifiers change. Nothing is loaded while one is missing. */
function useDataset<T>(load: (...ids: string[]) => Promise<T>, ...ids: (string | null)[]): Dataset<T> {
  const key = ids.includes(null) ? null : JSON.stringify(ids);
  const [answer, setAnswer] = useState<{ key: string | null; data: T | null; error: unknown }>({
    key: null,
    data: null,
    error: null,
  });

  useEffect(() => {
    if (key === null) return;
    let current = true;
    (async () => {
      try {
        const data = await load(...(JSON.parse(key) as string[]));
        if (current) setAnswer({ key, data: data ?? null, error: null });
      } catch (error) {
        if (current) setAnswer({ key, data: null, error });
      }
    })();
    return () => { current = false; };
  }, [key, load]);

  if (key === null) return { data: null, loading: false, error: null };
  return answer.key === key
    ? { data: answer.data, loading: false, error: answer.error }
    : { data: null, loading: true, error: null };
}

export function usePopulation(id: string | null) {
  return useDataset(getPopulation, id);
}


export function usePopulationPreview(id: string | null) {
  return useDataset(getPopulationPreview, id);
}

export function usePopulationProfile(id: string | null) {
  return useDataset(getPopulationProfile, id);
}

const loadCrosstab = (id: string, colA: string, colB: string, count: string) =>
  getPopulationCrosstab(id, colA, colB, count as CountOf);

export function usePopulationCrosstab(
  id: string | null,
  colA: string | null,
  colB: string | null,
  count: CountOf = "rows",
) {
  return useDataset(loadCrosstab, id, colA, colB, count);
}
