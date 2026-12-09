import assert from "node:assert/strict";
import { test } from "node:test";
import { makeChartPdf } from "./chart-download.ts";

test("the one-page PDF has byte-accurate offsets and keeps the JPEG bytes", async () => {
  const jpeg = Uint8Array.of(0xff, 0xd8, 0x0a, 0x00, 0xff, 0xd9);
  const file = makeChartPdf(jpeg.buffer, 1200, 1697);
  assert.equal(file.type, "application/pdf");
  const bytes = Buffer.from(await file.arrayBuffer());
  const text = bytes.toString("latin1");
  const pointer = Number(/startxref\n(\d+)/.exec(text)[1]);
  assert.equal(bytes.subarray(pointer, pointer + 4).toString(), "xref");
  const offsets = [...text.matchAll(/^(\d{10}) 00000 n /gm)].map(match => Number(match[1]));
  assert.equal(offsets.length, 5);
  for (const [index, offset] of offsets.entries()) {
    assert.equal(bytes.subarray(offset, offset + 7).toString(), `${index + 1} 0 obj`);
  }
  assert.ok(bytes.includes(Buffer.from(jpeg)));
  assert.match(text, /\/Count 1/);
  assert.match(text, /\/Filter \/DCTDecode \/Length 6/);
});
