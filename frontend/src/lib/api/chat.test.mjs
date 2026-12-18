import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { replyLanguage, parseSavedAnswer, askCompoundChat, askGroundedChat, chatIssue, parseCompoundChat } from "./chat.ts";
import { createSaved, readSavedTurns, savedError, sendSaved } from "./conversations.ts";
import { resolveSafePostLoginRedirect } from "../auth/navigation.ts";

const id = "00000000-0000-0000-0000-000000000009";
const input = { question: "Which house is my Moon in?", language: "en", snapshot_id: id };
const body = {
  language: "en",
  outcome: "answered",
  answer: "Moon is in house 5.",
  claims: [{ kind: "chart_fact", target: { topic: "planet_in_house", planet: "Moon", house: 5 },
    text: "Moon is in house 5.", conditional: false, citation_id: null }],
  citations: [], disclaimer: null,
  snapshot: { snapshot_id: id, time_certainty: "exact", is_current_profile_revision: true },
  evaluated_at: null,
};

test("only explicit language commands change the reply preference", () => {
  assert.equal(replyLanguage("नेपालीमा बुझाउनुहोस्।", "en"), "ne");
  assert.equal(replyLanguage("अनि यसको नक्षत्र के हो?", "en"), "en");
  assert.equal(replyLanguage("Mero Jupiter chai?", "ne"), "ne");
  assert.equal(replyLanguage("In English?", "ne"), "en");
  assert.equal(replyLanguage("नेपालीमा।", "en"), "ne");
});

test("saved overviews require a bounded, current chart and the original dynamic instant", async () => {
  const overview = { snapshot: body.snapshot, title: "Periods", method: "vimshottari-v1",
    lines: ["Synthetic interval"], limitation: "Timing only", evaluated_at: "2026-12-13T01:00:00Z",
    topic: { kind: "periods", planet: null, house: null } };
  const response = { language: "en", format: "parts-v1", parts: [], overview,
    outcome: "answered", disclaimer: "Fixture", fallback_code: null, message: null };
  const parse = value => parseSavedAnswer(value, input, new AbortController().signal);
  assert.deepEqual(await parse(response), response);
  for (const change of [{ evaluated_at: null }, { lines: Array(17).fill("extra") },
    { snapshot: { ...body.snapshot, snapshot_id: "other" } },
    { snapshot: { ...body.snapshot, is_current_profile_revision: false } },
    { topic: { ...overview.topic, kind: "yoga" } }, { extra: "unbound" }]) {
    await assert.rejects(parse({ ...response, overview: { ...overview, ...change } }));
  }
  await assert.rejects(parse({ ...response, generation: "fallback", explanations: [] }));
});

test("POSTs only the single question and selected snapshot, with single token refresh", async () => {
  const requests = [];
  const response = await askGroundedChat({
    getAccessToken: async () => "test-first",
    onUnauthorizedRefresh: async (token) => {
      assert.equal(token, "test-first");
      return "test-second";
    },
    fetchImpl: async (url, init) => {
      assert.match(url, /\/api\/v1\/chat$/);
      assert.equal(init.method, "POST");
      assert.equal(init.credentials, "omit");
      assert.equal(init.cache, "no-store");
      assert.deepEqual(JSON.parse(init.body), input);
      requests.push(init.headers.Authorization);
      return requests.length === 1 ? Response.json({}, { status: 401 }) : Response.json(body);
    },
  }, input, new AbortController().signal);
  assert.deepEqual(response, body);
  assert.deepEqual(requests, ["Bearer test-first", "Bearer test-second"]);
});

test("only accepts bounded current chart summaries with the right time and no review claim", async () => {
  const summary = { ...body, calculation: "get_house_details", claims: [], approved_passage: null,
    reviewable_claim: null, disclaimer: "Synthetic", answer: "House 5 contains Moon." };
  const send = value => askCompoundChat({
    getAccessToken: async () => "test",
    fetchImpl: async () => Response.json(value),
  }, input, new AbortController().signal);
  assert.deepEqual(await send(summary), summary);
  const saved = value => parseSavedAnswer(value, input, new AbortController().signal);
  assert.deepEqual(await saved(summary), summary);
  await assert.rejects(saved(body));
  await assert.rejects(saved({ ...summary, generation: "generated" }));
  await assert.rejects(saved({ ...summary, evaluated_at: "2026-01-01T00:00:00Z" }));
  for (const changes of [
    { calculation: "publish" }, { answer: "x".repeat(401) }, { claims: body.claims },
    { snapshot: { ...summary.snapshot, is_current_profile_revision: false } },
    { snapshot: { ...summary.snapshot, snapshot_id: "another" } },
    { calculation: "get_transit_details" }, { approved_passage: "unverified" },
  ]) await assert.rejects(send({ ...summary, ...changes }));
});

test("rejects mismatched response scope and fabricated or malformed citation structures", async () => {
  for (const response of [
    { ...body, language: "ne" },
    { ...body, snapshot: { ...body.snapshot, snapshot_id: "other" } },
    { ...body, claims: [{ ...body.claims[0], citation_id: "missing@1/ref@1" }] },
    { ...body, outcome: "insufficient_knowledge" },
    { ...body, evaluated_at: "invalid" },
    { ...body, approved_passage: "A fact response cannot carry an approved passage." },
  ]) {
    await assert.rejects(askGroundedChat({
      getAccessToken: async () => "test-only",
      fetchImpl: async () => Response.json(response),
    }, input, new AbortController().signal), /Invalid grounded chat response/);
  }
});

test("keeps fallback text and classifies sanitized transport errors", async () => {
  const request = { question: "चन्द्रमा के हो?", language: "ne" };
  const fallback = { ...body, language: "ne", answer: "पर्याप्त सामग्री उपलब्ध छैन।",
    outcome: "insufficient_knowledge", snapshot: null, claims: [] };
  for (const [status, expected] of [[401, "session"], [404, "missing"], [422, "invalid"], [429, "rateLimit"], [503, "unavailable"]]) {
    await assert.rejects(askGroundedChat({
      getAccessToken: async () => "test-only",
      fetchImpl: async () => Response.json({ detail: "not displayed" }, { status }),
    }, request, new AbortController().signal), (error) => chatIssue(error) === expected);
  }
  assert.deepEqual(await askGroundedChat({
    getAccessToken: async () => "test-only",
    fetchImpl: async (_url, init) => {
      assert.equal("snapshot_id" in JSON.parse(init.body), false);
      return Response.json(fallback);
    },
  }, request, new AbortController().signal), fallback);
});

test("does not retry or dispatch after a request was aborted during refresh", async () => {
  const controller = new AbortController();
  let dispatches = 0;
  await assert.rejects(askGroundedChat({
    getAccessToken: async () => "test-only",
    onUnauthorizedRefresh: async () => {
      controller.abort();
      return "test-refresh";
    },
    fetchImpl: async () => {
      dispatches++;
      return Response.json({}, { status: 401 });
    },
  }, input, controller.signal), { name: "AbortError" });
  assert.equal(dispatches, 1);
});

test("validates reviewable_claim bridge when present and rejects malformed reviewable claims", async () => {
  const withBridge = {
    ...body,
    reviewable_claim: {
      kind: "chart_fact",
      fact_id: "f_moon",
      target: { topic: "planet_in_house", planet: "Moon", house: 5 },
      certainty: "exact",
    },
  };
  const valid = await askGroundedChat({
    getAccessToken: async () => "test-only",
    fetchImpl: async () => Response.json(withBridge),
  }, input, new AbortController().signal);
  assert.deepEqual(valid.reviewable_claim, withBridge.reviewable_claim);

  for (const invalidBridge of [
    { ...body, reviewable_claim: { kind: "general_explanation", target: { topic: "planet_general", planet: "Moon" }, citation_id: "src@1/ch@1" } },
    { ...body, reviewable_claim: { kind: "chart_fact", fact_id: "", target: { topic: "planet_in_house", planet: "Moon", house: 5 }, certainty: "exact" } },
  ]) {
    await assert.rejects(askGroundedChat({
      getAccessToken: async () => "test-only",
      fetchImpl: async () => Response.json(invalidBridge),
    }, input, new AbortController().signal), /Invalid grounded chat response/);
  }
});

test("localized controls have parity and assistant and reviews are allowed sign-in return paths", () => {
  const labels = (locale) => JSON.parse(readFileSync(new URL(`../../i18n/${locale}.json`, import.meta.url))).groundedChat;
  const keys = (node) => Object.entries(node).flatMap(([key, value]) =>
    value && typeof value === "object" && !Array.isArray(value) ? [key, ...keys(value)] : [key]);
  assert.deepEqual(keys(labels("en")), keys(labels("ne")));
  assert.equal(resolveSafePostLoginRedirect("/user/assistant"), "/user/assistant");
  assert.equal(resolveSafePostLoginRedirect("/user/reviews"), "/user/reviews");
});

test("negotiates parts-v1 and rejects contradictory claims, changed text and neighboring citations", async () => {
  const basePart = { disposition: "supported", snapshot: null, evaluated_at: null };
  const text = "A synthetic two-line passage.\nExact  wording.";
  const makePart = (planet, number) => {
    const target = { topic: "planet_general", planet };
    const citation_id = `source-${number}@1/concept@1`;
    const reviewable_claim = { kind: "general_explanation", target, citation_id };
    return {
      ...basePart, id: `part-${number}`, approved_passage: text, reviewable_claim,
      claim: { ...reviewable_claim, text: "Traditional explanation", conditional: false },
      citation: { citation_id, applicability: target, content_sha256: createHash("sha256").update(text).digest("hex"),
        source_version: 1, language: "en", tier: 2, title: "Synthetic source", attribution: "Synthetic fixture",
        author: null, edition: null, chapter: null, page: null, verse: null },
    };
  };
  const house = makePart("Moon", 1);
  house.claim.target = house.reviewable_claim.target = house.citation.applicability =
    { topic: "house_general", house: 10 };
  const career = { format: "parts-v1", language: "en", outcome: "answered", parts: [house],
    disclaimer: "Fixture", message: null, fallback_code: null,
    overview: { snapshot: body.snapshot, title: "Career", method: "Whole Sign", lines: ["House 10"],
      limitation: "Study only", evaluated_at: "2026-12-13T01:00:00Z",
      topic: { kind: "career", planet: null, house: null } } };
  const parse = value => parseSavedAnswer(value, input, new AbortController().signal);
  assert.deepEqual(await parse(career), career);
  await assert.rejects(parse({ ...career, parts: [makePart("Moon", 1)] }));
  await assert.rejects(parse({ ...career, overview: { ...career.overview,
    topic: { ...career.overview.topic, kind: "education" }, evaluated_at: null } }));
  const first = makePart("Moon", 1);
  const second = makePart("Venus", 2);
  const unavailable = { id: "part-3", disposition: "unavailable", reason: "insufficient_knowledge", message: "Unavailable" };
  const response = { format: "parts-v1", language: "en", outcome: "partial", parts: [first, second, unavailable],
    disclaimer: "Traditional reflection only.", message: null, fallback_code: null };
  const get = (payload) => askCompoundChat({
    getAccessToken: async () => "synthetic",
    fetchImpl: async (url, init) => {
      assert.match(url, /\/chat\?format=parts-v1$/);
      assert.deepEqual(JSON.parse(init.body), input);
      return Response.json(payload);
    },
  }, input, new AbortController().signal);
  assert.deepEqual(await get(response), response);
  const colour = makePart("Moon", 1);
  colour.claim.target.association = "colour";
  const lesson = { ...response, outcome: "answered", parts: [colour] };
  assert.deepEqual(await get(lesson), lesson);
  await assert.rejects(get({ ...lesson, parts: [{ ...colour, citation: first.citation }] }));
  await assert.rejects(get({ ...lesson, parts: [{ ...first, citation: colour.citation }] }));
  colour.claim.target.association = "luck";
  await assert.rejects(get(lesson));
  assert.deepEqual(await get(body), body);
  const generated = { ...response, parts: [first], outcome: "answered", generation: "generated",
    explanation: "A synthetic explanation.", caveat: null };
  assert.deepEqual(await get(generated), generated);
  await assert.rejects(parseCompoundChat(generated, input, new AbortController().signal));
  const item = { part_id: "part-2", explanation: "An explanation.", caveat: "Traditional only." };
  const personalized = { ...response, generation: "personalized", explanations: [item] };
  assert.deepEqual(await get(personalized), personalized);
  await assert.rejects(parseCompoundChat(personalized, input, new AbortController().signal));
  for (const bad of [
    { ...personalized, generation: "fallback" },
    { ...personalized, explanations: [item, item] },
    { ...personalized, explanations: [{ ...item, part_id: "part-3" }] },
    { ...personalized, explanations: [{ ...item, caveat: "" }] },
    { ...personalized, explanations: [{ ...item, citation_id: "invented" }] },
    { ...generated, generation: "fallback" },
    { ...generated, parts: [first, second] },
    { ...generated, explanation: "" },
    { ...body, generation: "generated", explanation: "Unbound." },
    { ...response, outcome: "answered" },
    { ...response, parts: [first, { ...first, id: "part-2" }, unavailable] },
    { ...response, parts: [{ ...first, approved_passage: text + " " }, second, unavailable] },
    { ...response, parts: [{ ...first, snapshot: body.snapshot }, second, unavailable] },
    { ...response, parts: [{ ...first, citation: { ...first.citation, applicability: second.claim.target } }, second, unavailable] },
    { ...response, parts: [{ ...first, reviewable_claim: second.reviewable_claim }, second, unavailable] },
    { ...response, parts: [first, second, { ...unavailable, citation: first.citation }] },
  ]) {
    await assert.rejects(get(bad), /Invalid grounded chat response/);
  }
  const fact = (number, house) => {
    const claim = { ...body.claims[0], target: { ...body.claims[0].target, house } };
    return { ...basePart, id: `part-${number}`, claim, citation: null, approved_passage: null,
      snapshot: body.snapshot, reviewable_claim: { kind: claim.kind, target: claim.target, certainty: "exact", fact_id: "f_moon" } };
  };
  await assert.rejects(get({ ...response, outcome: "answered", parts: [fact(1, 5), fact(2, 6)] }),
    /Invalid grounded chat response/);
  const dignity = { topic: "planet_in_sign", planet: "Moon", sign: "Taurus", dignity: "exalted" };
  const interpreted = (target, applicability = target) => ({
    ...response, outcome: "answered", parts: [{
      ...first, snapshot: body.snapshot,
      claim: { ...first.claim, kind: "interpretation", target, text: "Moon in Taurus, exalted." },
      citation: { ...first.citation, applicability },
      reviewable_claim: { kind: "interpretation", citation_id: first.citation.citation_id,
        basis: { ...fact(1, 5).reviewable_claim, target } },
    }],
  });
  assert.deepEqual(await get(interpreted(dignity)), interpreted(dignity));
  for (const wrong of [
    interpreted(dignity, { ...dignity, dignity: "moolatrikona" }),
    interpreted(dignity, { topic: "planet_in_sign", planet: "Moon", sign: "Taurus" }),
    interpreted({ ...dignity, dignity: "unknown" }),
    interpreted({ ...dignity, planet: "Rahu" }),
    interpreted({ ...dignity, strength: "strong" }),
  ]) await assert.rejects(get(wrong), /Invalid grounded chat response/);
});

test("saved creation requires explicit scope and consent with no shared HTTP caching", async () => {
  const base = { id, title: "Synthetic title", scope: "general", snapshot_id: null, snapshot_revision: null,
    is_current_profile_revision: null, time_certainty: null, revision: 1, turn_count: 0,
    expires_at: "2026-12-31T12:00:00Z" };
  const start = (data) => createSaved({
    signal: new AbortController().signal,
    config: { getAccessToken: async () => "synthetic", fetchImpl: async (url, init) => {
      assert.match(url, /\/conversations$/);
      assert.equal(init.cache, "no-store");
      assert.deepEqual(JSON.parse(init.body), { title: base.title, scope: "general", snapshot_id: null, confirm_storage: true });
      return Response.json(data);
    } },
  }, base.title, null);
  assert.deepEqual(await start(base), base);
  await assert.rejects(start({ ...base, snapshot_id: id }), /Invalid saved conversation response/);
});

test("saved history and replay retain withheld answers and reject inconsistent receipts", async () => {
  const conversation = { id, title: "Synthetic title", scope: "general", snapshot_id: null, snapshot_revision: null,
    is_current_profile_revision: null, time_certainty: null, revision: 2, turn_count: 1,
    expires_at: "2026-12-31T12:00:00Z" };
  const item = { id, position: 1, question: "What is Moon?", language: "en", follow_up: false, response: null };
  const call = (data, status = 200) => ({ signal: new AbortController().signal,
    config: { getAccessToken: async () => "synthetic", fetchImpl: async (url, init) => {
      assert.match(url, new RegExp(`/conversations/${id}/turns$`));
      assert.equal(init.cache, "no-store");
      return Response.json(data, { status });
    } },
  });
  assert.deepEqual((await readSavedTurns(call({ conversation, items: [item], before: null }), id)).items, [item]);
  await assert.rejects(readSavedTurns(call({ conversation, items: [item, item], before: null }), id));
  const submit = { request_id: id, expected_revision: 1, language: "en", question: item.question };
  assert.equal((await sendSaved(call({ conversation, turn: item, transient_response: null }), id, submit)).item.response, null);
  await assert.rejects(sendSaved(call({ conversation, turn: { ...item, question: "Other" }, transient_response: null }), id, submit));
  await assert.rejects(sendSaved(call({ detail: "follow_up_unavailable" }, 409), id, submit),
    (error) => savedError(error) === "followUpUnavailable");
});
