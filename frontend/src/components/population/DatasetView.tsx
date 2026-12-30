// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Shows a table once the server has given it, and says why when it cannot. */

import type { ReactNode } from "react";

import type { Dataset } from "@/hooks/useApi";
import { t } from "@/language";
import { reasonOf } from "@/utils/errors";

export function DatasetView<T>({ dataset, children }: { dataset: Dataset<T>; children: (data: T) => ReactNode }) {
  if (dataset.data) return children(dataset.data);
  if (dataset.error) {
    return (
      <p role="alert" className="p-6 text-sm text-red-700">
        {t.populations.notShown(reasonOf(dataset.error))}
      </p>
    );
  }
  return dataset.loading ? <p className="p-6 text-sm text-slate-400">{t.populations.loadingData}</p> : null;
}
