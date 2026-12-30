import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { setAuthToken } from "@/api/client";
import { getEffects, getSensitivity } from "@/api/indicators";
import type { AboutRun, SensitivityResponse } from "@/api/types";
import { rangeOf } from "@/components/simulation/effects";
import { RunViews } from "@/components/simulation/RunViews";
import { setLanguage } from "@/language";
import { Chart } from "@/components/charts/Chart";
import { type Column, type Line, partsOf } from "@/components/charts/table";
import "./index.css";
const DEC: Line[] = ["maison, gaz", "maison, fioul", "appartement, gaz"].flatMap((group, g) => ["pompe à chaleur", "chaudière à gaz", "réseau de chaleur"].map((option, o) => ({
  group, option, before: [[0.2, 0.75, 0.05], [0.4, 0.55, 0.05], [0.05, 0.75, 0.2]][g][o], after: [[0.35, 0.58, 0.07], [0.6, 0.33, 0.07], [0.1, 0.6, 0.3]][g][o], weight: [9e6, 3e6, 7e6][g] })));
const pc: Column["text"] = (v) => `${Math.round(Number(v) * 100)} %`;
const col = (key: string, name: string, text: Column["text"] = String): Column => ({ key, name, text });
const before = { ...col("before", "Avant", pc), pale: true }; const after = col("after", "Après", pc); const option = partsOf(col("option", "Option"), DEC);
const Decisions = () => <div className="space-y-6">
  <Chart title="Que choisissent les ménages ? (chiffres inventés)" lines={DEC} file="a" drawing={{ form: "bars", by: col("group", "Logement"), values: [before, after], parts: option, stacked: "parts" }} />
  <Chart title="Combien choisissent chaque option ? (chiffres inventés)" lines={DEC} file="b" drawing={{ form: "bars", by: col("group", "Logement"), values: [before, after], parts: option }} />
  <Chart title="Qui change d'avis ? (chiffres inventés)" lines={DEC} file="c" drawing={{ form: "points", x: before, y: after, size: col("weight", "Ménages"), parts: option, equal: true }} />
</div>;

const q = new URLSearchParams(location.search);
const runs = q.get("runs")!.split(",").map((one) => { const [id, label] = one.split(":"); return { id, label: label ?? "" }; });
setLanguage((q.get("lang") ?? "fr") as "fr" | "en");
function Demo() {
  const [found, setFound] = useState<Record<string, SensitivityResponse>>({});
  const [about, setAbout] = useState<{ metadata: AboutRun; years: number[] }[]>([]);
  useEffect(() => { void Promise.all(runs.map(({ id }) => getEffects(id))).then((all) => setAbout(all.map(({ metadata, data }) => ({ metadata, years: [...new Set(data.year)] })))); for (const { id } of runs) getSensitivity(id).then((one) => setFound((all) => ({ ...all, [id]: one })), () => undefined); }, []);
  if (about.length === 0) return null;
  return <main className="mx-auto max-w-[1100px] bg-white p-3 font-sans"><RunViews runs={runs.map((run, i) => ({ ...run, metadata: about[i].metadata }))} years={about[0].years} year={Number(q.get("year") ?? 2026)} source="Taxe carbone à 100 € par tonne, rendue aux ménages à parts égales. Population : ménages français, 2019. ReformLab." rangeOf={(run, column, year) => rangeOf(found[run] ?? null, column, year)} /></main>;
}
fetch("/api/auth/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: '{"password":"x"}' }).then((r) => r.json()).then(({ token }) => { setAuthToken(token); createRoot(document.getElementById("root")!).render(q.has("decisions") ? <main className="mx-auto max-w-[1100px] bg-white p-3 font-sans"><Decisions /></main> : <Demo />); });
