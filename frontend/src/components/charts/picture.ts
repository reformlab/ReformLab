// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** A chart as an image, with its question, its legend and its source: it can be read away from the screen. */

/** Twice the size on screen, sharp once printed. */
const SCALE = 2;
const EDGE = 24;
const DRAWN = ["fill", "stroke", "fill-opacity", "font-size", "font-family", "font-weight", "opacity"];

/** The drawing alone, with the colours and letters that the page gives it. */
function alone(svg: SVGSVGElement): Promise<HTMLImageElement> {
  const copy = svg.cloneNode(true) as SVGSVGElement;
  const [from, to] = [svg, copy].map((one) => [one, ...one.querySelectorAll<SVGElement>("*")]);
  from.forEach((element, i) => {
    const style = getComputedStyle(element);
    for (const name of DRAWN) to[i].style.setProperty(name, style.getPropertyValue(name));
  });
  copy.querySelectorAll(".recharts-tooltip-cursor").forEach((cursor) => { cursor.remove(); });
  const { width, height } = svg.getBoundingClientRect();
  copy.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  copy.setAttribute("width", String(width));
  copy.setAttribute("height", String(height));
  const image = new Image(width * SCALE, height * SCALE);
  image.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(new XMLSerializer().serializeToString(copy))}`;
  return image.decode().then(() => image);
}

/** Put on one image the texts above, what `body` shows (drawings, squares of colour, elements marked `data-ink`), and the texts below. */
export async function pictureOf(body: HTMLElement, { title, note, source }: { title: string; note: string; source: string }): Promise<Blob> {
  const frame = body.getBoundingClientRect();
  const canvas = document.createElement("canvas");
  const pen = canvas.getContext("2d");
  if (!pen) throw new Error("This browser cannot draw an image");
  const { fontFamily } = getComputedStyle(body);
  const linesOf = (text: string, font: string) => {
    pen.font = font;
    return text.split(" ").reduce<string[]>((lines, word) => {
      const longer = `${lines[lines.length - 1]} ${word}`;
      return lines.length > 0 && pen.measureText(longer).width <= frame.width ? [...lines.slice(0, -1), longer] : [...lines, word];
    }, []);
  };
  const blocks = [
    { text: title, font: `600 18px ${fontFamily}`, color: "#0f172a", line: 24 },
    { text: note, font: `400 12px ${fontFamily}`, color: "#475569", line: 17 },
    { text: source, font: `400 11px ${fontFamily}`, color: "#64748b", line: 15 },
  ].map((block) => ({ ...block, lines: block.text ? linesOf(block.text, block.font) : [] }));
  const heightOf = ({ lines, line }: (typeof blocks)[number]) => lines.length * line;
  const top = EDGE + heightOf(blocks[0]) + heightOf(blocks[1]) + 12;

  canvas.width = (frame.width + 2 * EDGE) * SCALE;
  canvas.height = (top + frame.height + 12 + heightOf(blocks[2]) + EDGE) * SCALE;
  pen.scale(SCALE, SCALE);
  pen.fillStyle = "white";
  pen.fillRect(0, 0, canvas.width, canvas.height);

  const write = (block: (typeof blocks)[number], from: number) => {
    [pen.font, pen.fillStyle, pen.textBaseline] = [block.font, block.color, "top"];
    block.lines.forEach((line, i) => { pen.fillText(line, EDGE, from + i * block.line); });
  };
  write(blocks[0], EDGE);
  write(blocks[1], EDGE + heightOf(blocks[0]));
  write(blocks[2], top + frame.height + 12);

  const placeOf = (element: Element) => {
    const { left, top: above, width, height } = element.getBoundingClientRect();
    return [left - frame.left + EDGE, above - frame.top + top, width, height] as const;
  };
  for (const element of body.querySelectorAll<HTMLElement>("[data-swatch], [data-ink]")) {
    if (element.closest(".recharts-tooltip-wrapper")) continue; // what is under the mouse
    const style = getComputedStyle(element);
    const [x, y, width, height] = placeOf(element);
    if (element.dataset.ink === undefined) {
      [pen.fillStyle, pen.globalAlpha] = [style.backgroundColor, Number(style.opacity)];
      pen.fillRect(x, y, width, height);
      pen.globalAlpha = 1;
    } else {
      [pen.font, pen.fillStyle, pen.textBaseline] = [`${style.fontWeight} ${style.fontSize} ${fontFamily}`, style.color, "middle"];
      pen.fillText(element.textContent ?? "", x, y + height / 2);
    }
  }
  for (const svg of body.querySelectorAll<SVGSVGElement>("svg.recharts-surface")) {
    pen.drawImage(await alone(svg), ...placeOf(svg));
  }
  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => { if (blob) resolve(blob); else reject(new Error("This browser cannot make an image")); }, "image/png");
  });
}
