import assert from "node:assert/strict";
import { test } from "node:test";
import { makeChartPdf, makeA4Pdf } from "./chart-download.ts";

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

test("report text preserves UTF-16, spans character maps and escapes PDF operators", async () => {
  const value = "कुण्डली ) Tj /Unsafe " + Array.from({length:260},(_,i)=>String.fromCodePoint(i+256)).join("") + "🌙";
  const file = makeA4Pdf([new ArrayBuffer(1)],1,1,[[{value,x:1,baseline:50,width:450,size:12}]]);
  const source = Buffer.from(await file.arrayBuffer()).toString("latin1");
  assert.ok(!source.includes("/Unsafe"));
  assert.match(source,/3 Tr/);
  assert.match(source,/<0915>/);
  assert.match(source,/<d83cdf19>/);
  assert.equal(source.match(/\/ToUnicode /g).length,2);
  for (const [index, offset] of [...source.matchAll(/^(\d{10}) 00000 n /gm)].entries()) {
    assert.ok(source.slice(Number(offset[1])).startsWith((index+1)+" 0 obj"));
  }
});
