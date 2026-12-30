// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { toast } from "sonner";

import { ApiError } from "@/api/client";
import { exportResult } from "@/api/results";

/** Download every row of a run, and say whether it worked: the user clicked for it. */
export async function downloadResult(runId: string | null | undefined, format: "csv" | "parquet"): Promise<void> {
  if (!runId) {
    toast.error("No results to export", { description: "Run a simulation first" });
    return;
  }
  try {
    await exportResult(runId, format);
    toast.success(`${format === "csv" ? "CSV" : "Parquet"} exported`);
  } catch (err) {
    if (err instanceof ApiError) toast.error(`${err.what} — ${err.why}`, { description: err.fix });
    else toast.error("Export failed");
  }
}
