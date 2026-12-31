import { it } from "vitest";
import fs from "node:fs";
import { setLanguage } from "@/language";
import recorded from "./__tests__/fixtures/making-answers.json";
import { textOfTable } from "@/utils/pasted-html";
import { newReading, propose } from "@/utils/table-reading";
import { emptyPopulation } from "@/utils/written-population";
it("x", () => {
  setLanguage("fr");
  const all = JSON.parse(fs.readFileSync("/tmp/claude-0/s/165121685739/scratchpad/popscreen/real.json", "utf8")) as { file: string; i: number; text: string; html: string }[];
  const columns = (recorded as any)["GET /api/populations/columns?unit=household"].columns ?? (recorded as any)["GET /api/populations/columns?unit=household"];
  const out: string[] = [];
  const say = (text: string) => {
    const p = propose(newReading(text), emptyPopulation(), columns);
    return [`  [${p.year ?? "-"}${p.versions.both ? " n/%" : ""}${p.crossed ? " crossed" : ""} x${p.counted}] ${p.cells[0].map((h, i) => `${h || "∅"}=${p.roles[i]}`).join(" | ")}`,
      ...p.cells.slice(1, 4).map((row, i) => `    ${p.lines[i]}: ${row.join(" | ")}`), `    … ${p.cells.length - 1} lines, left out ${p.sorted.leftOut.map((l) => `${l.line} ${l.words.slice(0, 30)} (${l.why})`).join("; ")}`,
      ...(p.sorted.wrongTotal ? [`    WRONG TOTAL ${JSON.stringify(p.sorted.wrongTotal)}`] : []), ...(p.sorted.wrongWhole ? [`    WHOLE ${p.sorted.wrongWhole}`] : []), ...(p.loose.length ? [`    LOOSE ${p.loose.join(" / ")}`] : []), ...(p.empty.length ? [`    EMPTY ${p.empty.length}`] : []), ...(p.noHeadings ? ["    NO HEADINGS"] : [])].join("\n");
  };
  for (const { file, i, text, html } of all) {
    const [one, other] = [say(textOfTable(html) ?? "none"), say(text)];
    out.push(`== ${file} ${i} ${text.split("\n")[1].slice(0, 110)}`, one, ...(one === other ? [] : ["  -- text only", other]));
  }
  fs.writeFileSync("/tmp/claude-0/s/165121685739/scratchpad/popscreen/real.txt", out.join("\n"));
});
