const CHART_SIZE = 1200;
const PAGE_WIDTH = 1200;
const PAGE_HEIGHT = 1697;
const PAPER = "#fcfbf8";
const INK = "#13293d";
const LINE = "#c3b8a1";
const geometryStyles = [
  "fill", "fill-opacity", "stroke", "stroke-width", "stroke-opacity",
  "stroke-linecap", "stroke-linejoin", "stroke-dasharray", "opacity",
] as const;

export interface ChartExportPage {
  brand: string;
  title: string;
  metadata: string[];
  columns: string[];
  rows: string[][];
  font: string;
}

function context(canvas: HTMLCanvasElement) {
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Chart rendering is unavailable");
  return ctx;
}

async function loadLocalImage(url: string, signal: AbortSignal): Promise<HTMLImageElement> {
  const image = new Image();
  try {
    return await new Promise((resolve, reject) => {
      const abort = () => {
        image.src = "";
        reject(signal.reason);
      };
      const finish = () => signal.removeEventListener("abort", abort);
      image.onload = () => { finish(); resolve(image); };
      image.onerror = () => { finish(); reject(new Error("Unable to render chart geometry")); };
      signal.throwIfAborted();
      signal.addEventListener("abort", abort, { once: true });
      image.src = url;
    });
  } finally {
    URL.revokeObjectURL(url);
  }
}

export async function renderChartImage(source: SVGSVGElement, signal: AbortSignal) {
  await source.ownerDocument.fonts.ready;
  signal.throwIfAborted();
  const view = source.viewBox.baseVal;
  const matrix = source.getCTM();
  if (!source.isConnected || !matrix || view.width <= 0 || view.width !== view.height) {
    throw new Error("The selected chart is unavailable");
  }
  const copy = source.cloneNode(true) as SVGSVGElement;
  const texts = [...source.querySelectorAll("text")];
  const original = [source, ...source.querySelectorAll<SVGElement>("*")];
  [copy, ...copy.querySelectorAll<SVGElement>("*")].forEach((node, i) => {
    const style = getComputedStyle(original[i]);
    for (const property of geometryStyles) node.style.setProperty(property, style.getPropertyValue(property));
  });
  // SVG images cannot reliably use the document's local fonts. Paint the same text
  // at the original SVG coordinates with the document's font shaping on the canvas.
  copy.querySelectorAll("text").forEach(node => node.remove());
  copy.setAttribute("width", String(CHART_SIZE));
  copy.setAttribute("height", String(CHART_SIZE));
  const svg = new XMLSerializer().serializeToString(copy);
  const diagram = await loadLocalImage(URL.createObjectURL(new Blob([svg], { type: "image/svg+xml" })), signal);
  signal.throwIfAborted();

  const canvas = source.ownerDocument.createElement("canvas");
  canvas.width = canvas.height = CHART_SIZE;
  const ctx = context(canvas);
  ctx.fillStyle = PAPER;
  ctx.fillRect(0, 0, CHART_SIZE, CHART_SIZE);
  ctx.drawImage(diagram, 0, 0, CHART_SIZE, CHART_SIZE);
  const scale = CHART_SIZE / view.width;
  const inverse = matrix.inverse();
  for (const label of texts) {
    const transform = label.getCTM();
    if (!transform || !label.textContent) continue;
    const style = getComputedStyle(label);
    const local = inverse.multiply(transform);
    ctx.save();
    ctx.scale(scale, scale);
    ctx.translate(-view.x, -view.y);
    ctx.transform(local.a, local.b, local.c, local.d, local.e, local.f);
    ctx.font = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
    ctx.fillStyle = style.fill;
    ctx.textAlign = style.textAnchor === "middle" ? "center" : style.textAnchor === "end" ? "right" : "left";
    ctx.fillText(label.textContent, label.x.baseVal.getItem(0).value, label.y.baseVal.getItem(0).value);
    ctx.restore();
  }
  return canvas;
}

export async function encodeCanvas(canvas: HTMLCanvasElement, type: string): Promise<Blob> {
  return new Promise((resolve, reject) => {
    canvas.toBlob(blob => {
      if (blob?.type === type) resolve(blob);
      else reject(new Error("Unable to encode chart image"));
    }, type, 0.97);
  });
}

export function makeChartPdf(jpeg: ArrayBuffer, width: number, height: number): Blob {
  return makeA4Pdf([jpeg], width, height);
}

export function makeA4Pdf(pages: readonly ArrayBuffer[], width: number, height: number): Blob {
  if (!pages.length) throw new Error("Empty report");
  const encode = (value: string) => new TextEncoder().encode(value);
  const parts: Uint8Array<ArrayBuffer>[] = [];
  const offsets = [0];
  let length = 0;
  const append = (part: string | Uint8Array<ArrayBuffer>) => {
    const bytes = typeof part === "string" ? encode(part) : part;
    parts.push(bytes);
    length += bytes.byteLength;
  };
  const object = (body: string, stream?: Uint8Array<ArrayBuffer>) => {
    const id = offsets.length;
    offsets.push(length);
    append(`${id} 0 obj\n${body}\n`);
    if (stream) {
      append("stream\n");
      append(stream);
      append("\nendstream\n");
    }
    append("endobj\n");
  };
  const page = encode("q\n595 0 0 842 0 0 cm\n/ChartPage Do\nQ\n");
  append("%PDF-1.4\n");
  object("<< /Type /Catalog /Pages 2 0 R >>");
  const kids = pages.map((_, i) => `${3 + i * 3} 0 R`).join(" ");
  object(`<< /Type /Pages /Kids [${kids}] /Count ${pages.length} >>`);
  for (const jpeg of pages) {
    const id = offsets.length;
    object(`<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /XObject << /ChartPage ${id + 1} 0 R >> >> /Contents ${id + 2} 0 R >>`);
    object(`<< /Type /XObject /Subtype /Image /Width ${width} /Height ${height} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${jpeg.byteLength} >>`, new Uint8Array(jpeg));
    object(`<< /Length ${page.byteLength} >>`, page);
  }
  const xref = length;
  append(`xref\n0 ${offsets.length}\n0000000000 65535 f \n`);
  for (const offset of offsets.slice(1)) append(`${String(offset).padStart(10, "0")} 00000 n \n`);
  append(`trailer\n<< /Size ${offsets.length} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`);
  return new Blob(parts, { type: "application/pdf" });
}

export async function renderChartPdf(chart: HTMLCanvasElement, page: ChartExportPage, signal: AbortSignal) {
  const canvas = chart.ownerDocument.createElement("canvas");
  canvas.width = PAGE_WIDTH;
  canvas.height = PAGE_HEIGHT;
  const ctx = context(canvas);
  ctx.fillStyle = PAPER;
  ctx.fillRect(0, 0, PAGE_WIDTH, PAGE_HEIGHT);
  ctx.fillStyle = INK;
  ctx.font = `700 52px ${page.font}`;
  ctx.fillText(page.brand, 72, 96, 1056);
  ctx.font = `600 31px ${page.font}`;
  ctx.fillText(page.title, 72, 149, 1056);
  ctx.drawImage(chart, 337, 177, 526, 526);
  ctx.font = `400 23px ${page.font}`;
  page.metadata.forEach((line, index) => ctx.fillText(line, 72, 754 + index * 36, 1056));

  const edges = [72, 255, 438, 569, 659, 887, 1128];
  const drawRow = (cells: string[], y: number) => cells.forEach((cell, col) => {
    ctx.fillText(cell, edges[col] + 8, y, edges[col + 1] - edges[col] - 16);
  });
  ctx.fillStyle = "#ede6d9";
  ctx.fillRect(72, 912, 1056, 62);
  ctx.fillStyle = INK;
  ctx.font = `600 21px ${page.font}`;
  drawRow(page.columns, 950);
  ctx.font = `400 22px ${page.font}`;
  page.rows.slice(0, 10).forEach((row, index) => {
    ctx.fillStyle = LINE;
    ctx.fillRect(72, 975 + index * 62, 1056, 1);
    ctx.fillStyle = INK;
    drawRow(row, 1011 + index * 62);
  });
  signal.throwIfAborted();
  const jpeg = await encodeCanvas(canvas, "image/jpeg");
  return makeChartPdf(await jpeg.arrayBuffer(), canvas.width, canvas.height);
}
