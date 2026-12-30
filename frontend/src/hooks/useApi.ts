// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What the screens read from the server without a click. */

import { useCallback, useEffect, useState } from "react";

import { getPopulation, getPopulationCrosstab, getPopulationPreview, getPopulationProfile } from "@/api/populations";
import type { CountOf } from "@/api/types";
import { reasonOf } from "@/utils/errors";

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

/** What the server says about one table. No data until it has answered, and none when it cannot. */
export interface Dataset<T> {
  data: T | null;
  loading: boolean;
  /** Why the server could not give the data. */
  error: string | null;
}

/** Load a table each time its identifiers change. Nothing is loaded while one is missing. */
function useDataset<T>(load: (...ids: string[]) => Promise<T>, ...ids: (string | null)[]): Dataset<T> {
  const key = ids.includes(null) ? null : JSON.stringify(ids);
  const [answer, setAnswer] = useState<{ key: string | null; data: T | null; error: string | null }>({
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
      } catch (err) {
        if (current) setAnswer({ key, data: null, error: reasonOf(err) });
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
