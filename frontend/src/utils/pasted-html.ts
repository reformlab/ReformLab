// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * A table copied from a page or a spreadsheet, with its merged cells. The text that a browser gives in place of it
 * leaves some empty cells out, so a heading can land above the wrong column. Nothing in the page is run or loaded.
 */

/** The words of a cell. A note such as "2023¹" is not a part of the number, and "m²" stays. */
function wordsIn(cell: Element): string {
  const copy = cell.cloneNode(true) as Element;
  copy.querySelectorAll("br").forEach((one) => { one.replaceWith(" "); });
  copy.querySelectorAll("sup").forEach((one) => {
    const [note, before] = [one.textContent.trim(), one.previousSibling?.textContent ?? ""];
    one.replaceWith(/m$/.test(before) && note === "2" ? "²" : /^\W*\d[\d\W]*$|^\(\w\)$/.test(note) ? "" : note);
  });
  const words = copy.textContent.replace(/[ \t\r\n]+/g, " ").replace(/^ | $/g, "");
  const under = Number(/mso-char-indent-count:\s*(\d)/.exec(cell.getAttribute("style") ?? "")?.[1] ?? 0);
  return `${"\u00a0".repeat(under)}${words}`; // a line under another one starts further
}

/** The text of the largest table, one line for each of its lines, with its title and its notes. Null without a table. */
export function textOfTable(html: string): string | null {
  const page = new DOMParser().parseFromString(html, "text/html");
  const [table] = [...page.querySelectorAll("table")].filter((one) => one.rows.length > 1).sort((one, other) => other.rows.length - one.rows.length);
  if (!table) return null;

  const all = [...table.rows];
  const headingRows = all.filter((row) => row.parentElement?.tagName === "THEAD").length;
  const cells: string[][] = all.map(() => []);
  const titles = [table.caption?.textContent ?? ""];
  all.forEach((row, i) => {
    if (i < headingRows && row.cells.length === 1 && headingRows > 1) return titles.push(row.cells[0].textContent); // above all the columns
    let place = 0;
    for (const cell of row.cells) {
      while (cells[i][place] !== undefined) place++;
      const words = wordsIn(cell);
      for (let down = 0; down < cell.rowSpan && all[i + down]?.parentElement === row.parentElement; down++) {
        // A heading is above each of its columns. Below, a figure counts once
        for (let across = 0; across < cell.colSpan; across++) cells[i + down][place + across] = across === 0 || i < headingRows ? words : "";
      }
    }
  });
  const width = Math.max(...cells.map((row) => row.length));
  const full = cells.map((row) => Array.from({ length: width }, (_, place) => row[place] ?? ""));
  const headings = headingRows > 0 ? [Array.from({ length: width }, (_, place) => [...new Set(full.slice(0, headingRows).map((row) => row[place].trim()).filter(Boolean))].join(", "))] : [];

  table.replaceWith("\u0001");
  page.querySelectorAll("p,div,section,figure,figcaption,h1,h2,h3,h4,h5,li,br,tr").forEach((one) => { one.append("\n"); });
  page.querySelectorAll("style,script,title").forEach((one) => { one.remove(); });
  const [before = "", after = ""] = page.documentElement.textContent.split("\u0001").map((text) => text.split("\n").map((line) => line.replace(/\s+/g, " ").trim()).filter(Boolean).join("\n"));
  return [before, ...titles.map((title) => title.replace(/\s+/g, " ").trim()), ...[...headings, ...full.slice(headingRows)].map((row) => row.join("\t")), after].filter((line) => line !== "").join("\n");
}
