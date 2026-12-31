// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What goes with what: the pairs that a table shows, and for each other one, a link that the user can suppose. */

import { ArrowUp } from "lucide-react";

import type { LinkedPair, TableColumn } from "@/api/types";
import { NumberField } from "@/components/maker/NumberField";
import { Select } from "@/components/ui/select";
import { say, t } from "@/language";
import { formatTyped } from "@/utils/formatters";
import { columnsOf, type Inputs, isNumber, linkIn, linkOf, nameOf, numberNamed, orderIn, withLink, withNumber, withOrder } from "@/utils/written-population";

/** Where a link can start from, before the user corrects it. Our choice: no source gives them. */
const STRENGTHS: { key: "little" | "much" | "littleLess" | "muchLess"; value: number; range: [number, number] }[] = [
  { key: "little", value: 0.2, range: [0, 0.4] },
  { key: "much", value: 0.5, range: [0.3, 0.7] },
  { key: "littleLess", value: -0.2, range: [-0.4, 0] },
  { key: "muchLess", value: -0.5, range: [-0.7, -0.3] },
];

interface LinksProps {
  inputs: Inputs;
  pairs: LinkedPair[];
  columns: TableColumn[];
  onChange: (inputs: Inputs) => void;
}

export function Links({ inputs, pairs, columns, onChange }: LinksProps) {
  const { description } = inputs;
  const given = columnsOf(description);
  const name = (column: string) => nameOf(description, column, columns);
  const there = pairs.filter((pair) => pair.columns.every((column) => given.includes(column)));
  const seen = there.filter(({ known }) => known === "seen");
  const others = there.filter(({ known }) => known !== "seen").map((pair) => ({ pair, link: linkOf(inputs, pair) }));
  const said = (pair: LinkedPair) => t.compared.pair(name(pair.columns[0]), name(pair.columns[1]));
  const without = others.filter(({ link }) => link === null).map(({ pair }) => said(pair));
  return (
    <div className="space-y-3 text-xs text-slate-700">
      {seen.length > 0 ? (
        <p><span className="font-medium text-slate-900">{t.compared.known.seen}</span>{t.colon}{seen.map(said).join(", ")}.</p>
      ) : null}
      <ul className="space-y-2">
        {others.map(({ pair, link }) => (link === null ? null : (
          <li key={pair.columns.join()} className="space-y-2 border-t border-slate-100 pt-2">
            <Link inputs={inputs} link={link} title={said(pair)} columns={columns} onChange={onChange} />
          </li>
        )))}
      </ul>
      {without.length > 0 ? <p className="border-t border-slate-100 pt-2 text-slate-600">{t.maker.links.cannot} {without.join(", ")}. {t.maker.links.cannotWhy}</p> : null}
    </div>
  );
}

function Link({ inputs, link, title, columns, onChange }: { inputs: Inputs; link: { column: string; to: string }; title: string; columns: TableColumn[]; onChange: (inputs: Inputs) => void }) {
  const { description } = inputs;
  const [now, order] = [linkIn(description, link), orderIn(description, link.column)];
  const number = numberNamed(description, now?.strength);
  const preset = STRENGTHS.find(({ value }) => value === number?.value)?.key ?? "written";
  const words = description.values?.[link.column] ?? {};
  const to = nameOf(description, link.to, columns);
  // Words are put in order: a link the other way is the reverse order
  const offered = isNumber(inputs, link.column) ? STRENGTHS : STRENGTHS.filter(({ value }) => value > 0);
  return (
    <>
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium text-slate-900">{title}</span>
        <Select aria-label={t.maker.links.of(title)} className="h-7 w-auto max-w-full text-xs" value={now ? preset : "none"}
          onChange={(event) => { onChange(withLink(inputs, link, STRENGTHS.find(({ key }) => key === event.target.value) ?? null, columns)); }}>
          <option value="none">{t.maker.links.none}</option>
          {now && preset === "written" ? <option value="written">{t.maker.links.written(number?.value == null ? "?" : formatTyped(number.value))}</option> : null}
          {offered.map(({ key }) => <option key={key} value={key}>{t.maker.links.strengths[key]}</option>)}
        </Select>
      </div>
      {now && number ? (
        <div className="space-y-2 pl-3">
          <NumberField number={number} signed onChange={(change) => { onChange(withNumber(inputs, number.name, change)); }} />
          {order ? (
            <div className="grid gap-x-3 sm:grid-cols-[12rem_minmax(0,1fr)]">
              <p className="font-medium text-slate-900">{t.maker.links.order(to)}</p>
              <ol className="list-decimal pl-4">
                {order.map((word, i) => {
                  const said = say(words[word] ?? word);
                  return (
                    <li key={word}>
                      {said}{" "}
                      {i > 0 ? (
                        <button type="button" aria-label={t.maker.links.moveUp(said)} className="align-middle text-blue-700"
                          onClick={() => { onChange(withOrder(inputs, link.column, [...order.slice(0, i - 1), word, order[i - 1], ...order.slice(i + 1)])); }}>
                          <ArrowUp className="h-3.5 w-3.5" />
                        </button>
                      ) : null}
                    </li>
                  );
                })}
              </ol>
            </div>
          ) : null}
        </div>
      ) : null}
    </>
  );
}
