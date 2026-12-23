import { encodeCanvas, makeA4Pdf, type PdfLine } from "@/lib/kundali/chart-download";
import type { Locale } from "@/lib/kundali/types";
import en from "@/i18n/reports.en.json";
import ne from "@/i18n/reports.ne.json";

export const reportMessages = { en, ne };
export const ink = "#2b1e1a", wine = "#502625", clay = "#873d2d", muted = "#625047";
const paper = "#f8f3e9", line = "#c5a995";
export const margin = 42, width = 511;
const bottom = 775;
const scale = 4;
type Paint = (ctx: CanvasRenderingContext2D) => void;
type Font = "body" | "display" | "data";

export async function stationery(locale: Locale, title: string, signal: AbortSignal) {
  const styles = getComputedStyle(document.documentElement);
  const body = styles.getPropertyValue("--heritage-font-body").trim();
  const fonts = {
    body, data: styles.getPropertyValue("--heritage-font-data").trim(),
    display: locale === "ne" ? body : styles.getPropertyValue("--heritage-font-display").trim(),
  };
  const logo = new Image();
  logo.src = `/brand/logo-${locale}-light.svg`;
  await Promise.all([logo.decode(), document.fonts.load(`11px ${body}`, "कुण्डली ABC"),
    document.fonts.load(`10px ${fonts.data}`, "0123")]);
  signal.throwIfAborted();
  const canvas = document.createElement("canvas");
  canvas.width = 595 * scale;
  canvas.height = 842 * scale;
  const context = canvas.getContext("2d", { alpha: false });
  if (!context) throw new Error("Canvas unavailable");
  const ctx = context;
  ctx.scale(scale, scale);
  const t = reportMessages[locale];
  const pages: Paint[][] = [];
  const layers: PdfLine[][] = [];
  function paint(c: CanvasRenderingContext2D, value: string, x: number, baseline: number, size: number) {
    const width = c.measureText(value).width;
    layers[layers.length - 1].push({ value, x: c.textAlign === "right" ? x - width : x, baseline, width, size });
    c.fillText(value, x, baseline);
  }
  let y = 0, heading = "";
  const font = (size: number, weight: number, face: Font) => `${weight} ${size}px ${fonts[face]}`;
  function wrap(value: string, max: number, style: string) {
    if (typeof value !== "string") throw new Error("Missing report value");
    ctx.font = style;
    const lines: string[] = [];
    for (const paragraph of value.split(/\r?\n/)) {
      let row = "";
      for (const word of paragraph.split(/\s+/)) {
        const next = row ? row + " " + word : word;
        if (ctx.measureText(next).width <= max) { row = next; continue; }
        if (row) lines.push(row);
        row = word;
        if (ctx.measureText(word).width > max) {
          row = "";
          for (const { segment } of new Intl.Segmenter(locale).segment(word)) {
            if (ctx.measureText(row + segment).width > max) { lines.push(row); row = ""; }
            row += segment;
          }
        }
      }
      lines.push(row);
    }
    return lines;
  }
  function page(name: string) {
    pages.push([]);
    heading = name;
    y = 85;
    text(name, pages.length === 1 ? 32 : 24, wine, "display", 400, 8);
  }
  function keep(height: number) {
    if (y + height > bottom) page(heading);
    if (y + height > bottom) throw new Error("Report block exceeds page");
  }
  function block(height: number, draw: (c: CanvasRenderingContext2D, top: number) => void) {
    keep(height);
    const top = y;
    pages[pages.length - 1].push(c => { c.save(); draw(c, top); c.restore(); });
    y += height;
  }
  function text(value: string, size = 11, color = ink, face: Font = "body", weight = 400, gap = 8) {
    const style = font(size, weight, face);
    const rows = wrap(value, width, style);
    const leading = size * 1.52;
    block(rows.length * leading + gap, (c, top) => {
      c.fillStyle = color;
      c.font = style;
      rows.forEach((r, i) => paint(c, r, margin, top + size + i * leading, size));
    });
  }
  // Lay out a short passage with its source on the same sheet, including
  // long Nepali translations. Measure using the same line breaks as paint.
  function measure(value: string, size: number, weight = 400) {
    return wrap(value, width, font(size, weight, "body")).length * size * 1.52;
  }
  function section(label: string, following = 44) {
    keep(39 + following);
    y += 10;
    text(label, 14, clay, "body", 650, 7);
  }
  function table(columns: number[], rows: string[][], header = true, size = 10.5, pad = 6) {
    const total = columns.reduce((a, b) => a + b);
    function row(cells: string[], head: boolean, index: number) {
      const style = font(size, head ? 650 : 450, "body");
      const lines = cells.map((cell, i) => wrap(cell, width * columns[i] / total - 14, style));
      const leading = size * 1.47;
      const h = pad * 2 + Math.max(...lines.map(part => part.length)) * leading;
      if (y + h > bottom) {
        page(heading);
        if (header && !head) row(rows[0], true, 0);
      }
      block(h, (c, top) => {
        c.fillStyle = head ? wine : index % 2 ? "#fff" : paper;
        c.fillRect(margin, top, width, h);
        c.font = style;
        let x = margin + 7;
        lines.forEach((part, i) => {
          c.fillStyle = head ? "#fff9f0" : i === 0 ? wine : ink;
          part.forEach((s, j) => paint(c, s, x, top + pad + size + 1 + j * leading, size));
          x += width * columns[i] / total;
        });
      });
    }
    rows.forEach((cells, i) => row(cells, header && i === 0, i));
    y += 10;
  }
  async function finish() {
    const bytes = [];
    try {
      for (const [i, draws] of pages.entries()) {
        signal.throwIfAborted();
        const c = ctx;
        c.fillStyle = "#fff";
        c.fillRect(0, 0, 595, 842);
        c.drawImage(logo, margin, 25, 36 * (locale === "ne" ? 145 : 197) / 64, 36);
        c.fillStyle = line;
        c.fillRect(margin, 69, width, .8);
        c.fillRect(margin, 785, width, .8);
        c.font = font(10, 600, "body");
        c.fillStyle = clay;
        c.textAlign = "right";
        c.fillText(i ? title : t.issued + "  ·  " + new Date().toISOString().slice(0, 10) + " UTC", margin + width, 49);
        c.fillText(`${t.page}  ${i + 1} / ${pages.length}`, margin + width, 806);
        c.textAlign = "left";
        c.fillStyle = muted;
        c.font = font(9, 450, "body");
        c.fillText(t.scope, margin, 806);
        layers.push([]);
        draws.forEach(draw => draw(c));
        bytes.push(await (await encodeCanvas(canvas, "image/jpeg")).arrayBuffer());
      }
      return makeA4Pdf(bytes, canvas.width, canvas.height, layers);
    } finally {
      canvas.width = canvas.height = 0;
    }
  }
  return { page, text, section, table, block, keep, measure, finish, fonts, t };
}

export type Paper = Awaited<ReturnType<typeof stationery>>;
