// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * A chart from a flat table: its question as a title, what it reads, its colours, the same figures in a table, and
 * both as files. What to draw is a description, `Drawing` in `table.ts`: nothing here knows what the figures are.
 */

import { Download, Table } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Safe } from "@/components/ui/safe";
import { t } from "@/language";
import { saveCsv, saveFile } from "@/utils/save-file";
import { Bars } from "./Bars";
import { Swatch } from "./Groups";
import { pictureOf } from "./picture";
import { Points } from "./Points";
import { Spread } from "./Spread";
import { type Column, columnsOf, type Drawing, legendOf, type Line, type Parts } from "./table";

/** A longer table is in the file only. */
const MOST_LINES = 100;
/** Two charts side by side need this width each. */
const NARROWEST = 420;

export interface ChartProps {
  /** The question that the chart answers. */
  title: string;
  /** What a bar, a box or a point is, for whom and when. */
  note?: string;
  lines: Line[];
  drawing: Drawing;
  /** A chart for each value of this column, all with the same scale. */
  panels?: Parts;
  /** These charts are not to be compared with each other: each has its own scale. */
  ownScales?: boolean;
  /** Figures that only the table shows. */
  more?: Column[];
  /** Said below the image. */
  source?: string;
  /** Name of the files, without the ending. */
  file: string;
}

/** An error in what it draws does not reach the rest of the page. */
export const Chart = (props: ChartProps) => <Safe chart><Figure {...props} /></Safe>;

function Figure({ title, note = "", lines, drawing, panels, ownScales, more = [], source = "", file }: ChartProps) {
  const body = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(640);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const element = body.current;
    if (!element) return undefined;
    const measure = () => { if (element.clientWidth > 0) setWidth(element.clientWidth); };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => { observer.disconnect(); };
  }, []);

  const legend = legendOf(drawing, lines);
  const shown = panels
    ? panels.values.map(({ name, value }) => ({ name, lines: lines.filter((line) => line[panels.key] === value) }))
    : [{ name: "", lines }];
  const beside = Math.min(shown.length, Math.max(1, Math.floor(width / NARROWEST)));
  const size = Math.floor((width - (beside - 1) * 16) / beside);
  const { groups, figures } = columnsOf(drawing, panels);

  const save = async () => {
    try {
      if (body.current) saveFile(await pictureOf(body.current, { title, note, source }), `${file}.png`);
    } catch {
      toast.error(t.charts.noImage);
    }
  };

  return (
    <figure className="space-y-2">
      <figcaption>
        <h3 className="text-base font-semibold text-slate-900">{title}</h3>
        {note ? <p className="text-xs text-slate-600">{note}</p> : null}
      </figcaption>

      <div ref={body} className="space-y-2">
        {legend.length > 0 ? (
          <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-700" aria-label={t.charts.colours}>
            {legend.map((part) => (
              <li key={part.name} className="flex items-center gap-1.5"><Swatch {...part} /><span data-ink>{part.name}</span></li>
            ))}
          </ul>
        ) : null}
        <div className="flex flex-wrap gap-4">
          {shown.map((panel) => (
            <div key={panel.name} role="group" aria-label={panel.name ? `${title} ${panel.name}` : title} style={{ width: size }}>
              {panel.name ? <p data-ink className="truncate text-xs font-semibold text-slate-900">{panel.name}</p> : null}
              <Drawn drawing={drawing} lines={panel.lines} panels={(ownScales ? [panel] : shown).map((one) => one.lines)} width={size} />
            </div>
          ))}
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        <Button variant="outline" size="sm" aria-expanded={open} onClick={() => { setOpen(!open); }}>
          <Table className="h-3.5 w-3.5" aria-hidden />{open ? t.charts.hide : t.charts.figures}
        </Button>
        <Button variant="outline" size="sm" onClick={() => { void save(); }}>
          <Download className="h-3.5 w-3.5" aria-hidden />{t.charts.image}
        </Button>
        <Button
          variant="outline"
          size="sm"
          onClick={() => { saveCsv(lines, file); }}
        >
          <Download className="h-3.5 w-3.5" aria-hidden />CSV
        </Button>
      </div>

      {open ? <Figures lines={lines} groups={groups} figures={[...more, ...figures]} /> : null}
    </figure>
  );
}

function Drawn({ drawing, ...rest }: { drawing: Drawing; lines: Line[]; panels: Line[][]; width: number }) {
  if (drawing.form === "bars") return <Bars drawing={drawing} {...rest} />;
  if (drawing.form === "spread") return <Spread drawing={drawing} {...rest} />;
  return <Points drawing={drawing} {...rest} />;
}

/** The lines that the chart draws, in words. `groups` are the columns that name a line. */
function Figures({ lines, groups, figures }: { lines: Line[]; groups: Column[]; figures: Column[] }) {
  const columns = [...groups, ...figures];
  const side = (i: number) => (i < groups.length ? "pr-3 text-left" : "pl-3");
  return (
    <div className="text-xs">
      <div className="max-h-96 overflow-auto">
        <table className="w-full text-right tabular-nums">
          <thead className="align-bottom text-slate-500">
            <tr>
              {columns.map(({ key, name }, i) => <th key={key} className={`${side(i)} font-medium`}>{name}</th>)}
            </tr>
          </thead>
          <tbody>
            {lines.slice(0, MOST_LINES).map((line, row) => (
              <tr key={row} className="border-t border-slate-100">
                {columns.map(({ key, text }, i) => <td key={key} className={`${side(i)} ${i < groups.length ? "" : "whitespace-nowrap"}`}>{text(line[key], line)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {lines.length > MOST_LINES ? <p className="mt-1 text-slate-500">{t.charts.moreLines(MOST_LINES)}</p> : null}
    </div>
  );
}
