import assert from "node:assert/strict";
import test from "node:test";
import { summarizeMilan } from "../src/lib/milan-summary.ts";
import { studyMilanDraft, syntheticMilan } from "./milan-composition-study.mjs";

test("shares keep ties, zero, equal, single and unavailable cases distinct", () => {
  const result = syntheticMilan();
  const summary = summarizeMilan(result);
  assert.equal(summary.total, 20.5);
  assert.deepEqual(summary.groups.map(g => g.items.map(p => p.id)), [
    ["varna", "vashya", "nadi"], ["bhakoot"], ["tara", "yoni", "graha_maitri", "gana"],
  ]);
  for (const part of result.components) part.half_points = 0;
  assert.equal(summarizeMilan(result).total, null);
  result.total_half_points = 0;
  assert.equal(summarizeMilan(result).total, 0);
  assert.equal(summarizeMilan(result).groups[0].label, "equal");
  for (const part of result.components.slice(1)) part.status = "unavailable";
  assert.equal(summarizeMilan(result).groups[0].label, "single");
  result.components[0].max_half_points = 0;
  assert.deepEqual(summarizeMilan(result), { total: null, parts: [], groups: [], unavailable: new Map() });
});

test("unavailable Kootas share only verified reasons and never become zero scores", () => {
  const result = syntheticMilan();
  const reasons = ["invalid_score", "ambiguous", "ruleset_unavailable", "ambiguous", "invalid_classification"];
  for (const [index, reason] of reasons.entries()) {
    Object.assign(result.components[index], { status: "unavailable", half_points: null, reason });
  }
  const summary = summarizeMilan(result);
  assert.equal(summary.total, null);
  assert.deepEqual([...summary.unavailable], [
    ["invalid_score", ["varna"]], ["ambiguous", ["vashya", "yoni"]],
    ["ruleset_unavailable", ["tara"]], ["invalid_classification", ["graha_maitri"]],
  ]);
  assert.deepEqual(summary.parts.map(p => p.id), ["gana", "bhakoot", "nadi"]);
  result.components[1].reason = null;
  assert.deepEqual(summarizeMilan(result).unavailable.get("ambiguous"), ["yoni"]);
});

const reply = prose => ({ choices: [{ finish_reason: "stop", message: { content: JSON.stringify({ prose }) } }] });

test("synthetic handwritten responses exercise free prose, never a published AI result", async () => {
  for (const [locale, paragraph] of [
    ["en", "The groups differ for [nadi], while the Moon sign gap falls outside the scoring set for [bhakoot]."],
    ["ne", "[nadi] का समूह फरक छन् भने चन्द्र राशिबीचको अन्तर [bhakoot] मा अङ्क पाउने सूचीमा पर्दैन।"],
  ]) {
    const result = await studyMilanDraft(locale, async request => {
      const facts = JSON.parse(request.messages[1].content);
      assert.deepEqual(Object.keys(facts), ["total", "maximum", "uncertainty", "scores"]);
      assert.equal(facts.scores.length, 8);
      for (const score of facts.scores) {
        assert.deepEqual(Object.keys(score), ["id", "score", "maximum", "explanation", "share"]);
      }
      return reply(paragraph);
    });
    assert.equal(result.status, "requires-human-review");
    assert.equal(result.draft, paragraph);
  }
});

test("disabled, failed, malformed and score-changing completions fall back", async () => {
  for (const complete of [undefined, async () => { throw Error(); }, () => ({}),
    () => reply("[nadi] 8 [bhakoot]"), () => reply("[nadi] ८ [bhakoot]"),
    () => reply("[nadi] and [unknown]"), () => reply("[nadi] and [nadi] [bhakoot]")]) {
    assert.deepEqual(await studyMilanDraft("en", complete), { status: "rule-based", draft: null });
  }
});
