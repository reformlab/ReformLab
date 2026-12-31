// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import { expect, it, vi } from "vitest";

import { getSensitivity } from "@/api/indicators";

it("asks the range of a run once, one run after the other, and again only after a failure", async () => {
  const waiting: ((response: Response) => void)[] = [];
  const server = vi.fn((_address: string, { body }: RequestInit) => new Promise<Response>((resolve) => {
    asked.push((JSON.parse(body as string) as { run_id: string }).run_id);
    waiting.push(resolve);
  }));
  const asked: string[] = [];
  vi.stubGlobal("fetch", server);

  const [first, again, second] = [getSensitivity("one"), getSensitivity("one"), getSensitivity("two")];
  await vi.waitFor(() => { expect(asked).toEqual(["one"]); });
  waiting[0](Response.json({ range: 1 }));
  expect(await Promise.all([first, again])).toEqual([{ range: 1 }, { range: 1 }]);
  await vi.waitFor(() => { expect(asked).toEqual(["one", "two"]); });
  waiting[1](Response.json({ detail: "no" }, { status: 500 }));
  await expect(second).rejects.toThrow();

  const retried = getSensitivity("two");
  await vi.waitFor(() => { expect(asked).toEqual(["one", "two", "two"]); });
  waiting[2](Response.json({ range: 2 }));
  expect(await retried).toEqual({ range: 2 });
});
