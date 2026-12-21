import assert from "node:assert/strict";
import test from "node:test";
import { syntheticMilan } from "../../../e2e/milan-composition-study.mjs";
import { SAMPLE_NORTH_LONDON_CHART_FACTS as chart } from "../kundali/sample-north-london.ts";
import { makeA4Pdf } from "../kundali/chart-download.ts";
import { verifyMilan, verifyNatal, readingFact } from "./checks.ts";
import en from "../../i18n/reports.en.json" with { type: "json" };
import ne from "../../i18n/reports.ne.json" with { type: "json" };

test("report translations are paired", () => {
  assert.deepEqual(Object.keys(en), Object.keys(ne));
  for (const key in en) assert.match(ne[key], /[\u0900-\u097f]/);
});

test("each A4 page addresses its own image and stream", async () => {
  const pages = [7, 11, 13].map(n => Uint8Array.from({ length: n }, () => 255).buffer);
  const pdf = await makeA4Pdf(pages, 2380, 3368).arrayBuffer();
  const data = Buffer.from(pdf).toString("latin1");
  assert.match(data, /\/Kids \[3 0 R 6 0 R 9 0 R\] \/Count 3/);
  const offsets = Array.from(data.matchAll(/^(\d{10}) 00000 n /gm), m => Number(m[1]));
  assert.equal(offsets.length, 11);
  offsets.forEach((offset, i) => assert.ok(data.startsWith(`${i + 1} 0 obj`, offset)));
  pages.forEach((page, i) => {
    const id = 3 + 3 * i;
    const body = data.slice(offsets[id - 1], offsets[id]);
    assert.ok(body.includes(`/ChartPage ${id + 1} 0 R`));
    assert.ok(body.includes(`/Contents ${id + 2} 0 R`));
    assert.ok(data.slice(offsets[id], offsets[id + 1]).includes(`/Length ${page.byteLength} `));
  });
  assert.throws(() => makeA4Pdf([], 1, 1));
});

test("Milan preserves zero scores, conditionality and unavailable components", () => {
  const score = { ...syntheticMilan(), methodology: "ashtakoota-maitreya8-eight-v1",
    methodology_revision: "dc468ded92798638f36a318838fc34eaf8623640" };
  verifyMilan(score, true);
  assert.throws(() => verifyMilan(score, false));
  assert.throws(() => verifyMilan({ ...score, total_half_points: 42 }, true));
  assert.throws(() => verifyMilan({ ...score, methodology_revision: "unknown" }, true));
  Object.assign(score.components[3], { status: "unavailable", reason: "ambiguous", half_points: null });
  assert.throws(() => verifyMilan(score, true));
  Object.assign(score, { total_half_points: null, certainty: "unavailable" });
  verifyMilan(score, true);
  score.components.reverse();
  assert.throws(() => verifyMilan(score, true));
});

const snapshot = { chart, snapshot_id: "test", time_certainty: "approximate",
  profile_revision: 3, is_current_profile_revision: true };

test("reject a reading for another placement, stale snapshot or mismatched certainty", () => {
  const target = { topic: "planet_in_sign", planet: "Sun", sign: "Taurus" };
  const part = { snapshot, reviewable_claim: { basis: { kind: "chart_fact", fact_id: "f_sun", target } } };
  assert.equal(readingFact(snapshot, part).planet, "Sun");
  for (const delta of [{ snapshot_id: "other" }, { time_certainty: "exact" }, { is_current_profile_revision: false }]) {
    assert.throws(() => readingFact(snapshot, { ...part, snapshot: { ...snapshot, ...delta } }));
  }
  target.sign = "Leo";
  assert.throws(() => readingFact(snapshot, part));
});

test("timing and dignities must belong to the same current chart", () => {
  const dignity = { snapshot_id: "test", rule_set: "parashara-ch3-v1", time_certainty: "approximate",
    placements: chart.facts.filter(f => f.type === "placement").map(f =>
      ({ planet: f.planet, classification: null, status: "unsupported" })) };
  const date = i => new Date(Date.UTC(2020 + i, 0)).toISOString();
  const dasha = { ...snapshot, chart_id: chart.chart_id, method: "vimshottari-v1",
    is_conditional: true, year_days: 365.25, start_utc: date(0), end_utc_exclusive: date(9),
    mahadashas: Array.from({ length: 9 }, (_, i) =>
      ({ level: "MD", start_utc: date(i), end_utc_exclusive: date(i + 1) })) };
  assert.equal(verifyNatal(snapshot, dignity, dasha).facts.length, 9);
  for (const delta of [{ chart_id: "wrong" }, { profile_revision: 4 }, { is_current_profile_revision: false },
    { year_days: 360 }, { is_conditional: false }, { mahadashas: [] }]) {
    assert.throws(() => verifyNatal(snapshot, dignity, { ...dasha, ...delta }));
  }
  assert.throws(() => verifyNatal(snapshot, { ...dignity, snapshot_id: "other" }, dasha));
  dasha.mahadashas[2].start_utc = date(1);
  assert.throws(() => verifyNatal(snapshot, dignity, dasha));
});
