import assert from "node:assert/strict";
import { createHash, randomUUID } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { createRequire } from "node:module";
import { test } from "node:test";
import { chromium, firefox, webkit } from "playwright";

const origin = process.env.KUNDALI_CHAT_TEST_ORIGIN ?? "http://127.0.0.1:3114";
const shots = process.env.KUNDALI_CHAT_SCREENSHOTS;
const evidence = process.env.KUNDALI_CHAT_EVIDENCE;
const zoomExtension = process.env.KUNDALI_CHAT_ZOOM_EXTENSION;
const axePath = createRequire(import.meta.url).resolve("axe-core/axe.min.js");
const snapshotId = "2b97cfa1-a291-45b4-a72d-2f8076067440";
const user = { id: "chat-browser", email: "chat-browser@example.com", role: "user", language: "en",
  is_active: true, created_at: "2026-01-01T00:00:00Z" };
const profile = { id: "2e9269c9-cba8-43eb-9cb7-4ec55964c081", owner_id: user.id,
  label: "Synthetic test profile", input_calendar: "AD", entered_date: "2015-04-25", date_ad: "2015-04-25",
  time_certainty: "approximate", time_local: "13:01:09", latitude: 0, longitude: 0,
  place_name: "Synthetic", timezone: "Etc/UTC", created_at: user.created_at, updated_at: user.created_at };
const logged = { en: "No approved source is available for this question.", ne: "यस प्रश्नका लागि स्वीकृत स्रोत उपलब्ध छैन।" };
const answer = { en: "With the approximate time, the Moon is in house five.", ne: "अनुमानित जन्मसमयअनुसार चन्द्रमा पाँचौँ भावमा छ।" };
const fixtureId = "browser-fixture@1/moon@1";
const approvedPassage = "A synthetic paraphrase — first line.\nSecond line with  two spaces.";
const citation = { citation_id: fixtureId, source_version: 1, language: "en", tier: 3,
  title: "Synthetic browser test source", attribution: "Synthetic UI fixture", author: null,
  edition: null, chapter: "2", page: "13", verse: null };
const headers = {
  "access-control-allow-origin": origin,
  "access-control-allow-headers": "Authorization, Content-Type",
  "access-control-allow-methods": "GET, POST, PATCH, DELETE, OPTIONS",
  "access-control-expose-headers": "Location",
};

function labels(locale) {
  return JSON.parse(readFileSync(new URL(`../src/i18n/${locale}.json`, import.meta.url), "utf8"));
}

async function mockApi(page, savedProfile = profile) {
  const requests = [];
  let signedIn = true;
  let account = user;
  const mint = () => {
    const exp = Math.floor(Date.now() / 1000) + 3600;
    const encode = (value) => Buffer.from(JSON.stringify(value)).toString("base64url");
    return { authenticated: true, user: account, expires_at: exp * 1000,
      access_token: `${encode({ alg: "HS256" })}.${encode({ sub: account.id, exp })}.sig` };
  };
  const controls = { requests, respond: null, reviews: [] };
  await page.route(/^https?:/, (route) => new URL(route.request().url()).origin === origin
    ? route.continue() : route.abort("blockedbyclient"));
  await page.route("**/api/auth/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/refresh")) {
      return route.fulfill({ json: signedIn ? mint() : { authenticated: false } });
    }
    if (path.endsWith("/login")) {
      account = { ...user, id: "second-chat-browser", email: "second-chat-browser@example.com" };
      signedIn = true;
      return route.fulfill({ json: mint() });
    }
    assert.ok(path.endsWith("/logout"));
    signedIn = false;
    return route.fulfill({ json: { local_cookie_cleared: true, backend_logout_request_completed: true,
      backend_revocation_state: "logout_request_accepted" } });
  });
  await page.route("**/api/v1/**", (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (request.method() === "OPTIONS") return route.fulfill({ status: 204, headers });
    if (request.method() === "GET" && ["/api/v1/milan", "/api/v1/panchang"].includes(path)) {
      return route.fulfill({ status: 204, headers });
    }
    if (path.endsWith("/profiles")) return route.fulfill({ headers, json: {
      items: account === user ? [savedProfile] : [], total: account === user ? 1 : 0, limit: 50, offset: 0,
    } });
    if (path.endsWith("/chart")) return route.fulfill({
      headers: { ...headers, Location: `/api/v1/charts/${snapshotId}` },
      json: { profile_id: savedProfile.id, profile_updated_at: savedProfile.updated_at, input_calendar: "AD",
        time_certainty: savedProfile.time_certainty, ...(savedProfile.time_certainty === "unknown" ? {
          moon: { chart_id: "m_mock", method: "moon-civil-window-v1", ayanamsha: "lahiri", utc_intervals: [],
            duration_seconds: 86400, ephemeris_source: "swieph", signs: { status: "stable", possible: [0] },
            nakshatras: { status: "uncertain", possible: ["Ashwini", "Bharani"] }, padas: { status: "unavailable", possible: [] } },
        } : { chart: { chart_id: "c_mock", engine_version: "0.2.0", facts: [],
          settings: { ayanamsha: "lahiri", node_type: "mean", house_system: "whole_sign", year_days: 365.25, preset: null },
          metadata: { datetime_utc_iso: "2015-04-25T13:01:09Z", ephemeris_source: "swieph" },
        } }) },
    });
    if (path.endsWith("/dasha") || path.endsWith("/dignity")) return route.fulfill({ headers, json: {} });
    if (path === "/api/v1/reviews" && request.method() === "POST") {
      const body = request.postDataJSON();
      controls.reviews.push(body);
      return route.fulfill({ headers, status: 201, json: {
        review_id: `00000000-0000-0000-0000-00000000000${controls.reviews.length}`,
        submission_reason: body.submission_reason, status: "submitted", language: body.language,
        evidence_scope: body.snapshot_id ? "chart" : "general", snapshot_id: body.snapshot_id,
        evidence_schema_version: 1, evidence_sha256: "a".repeat(64), consent_granted_at: user.created_at,
        consent_withdrawn_at: null, evidence_purged_at: null, created_at: user.created_at,
        completed_at: null, cancelled_at: null, decision: null,
      } });
    }
    if (path.startsWith("/api/v1/conversations") && controls.conversations) {
      return controls.conversations(route, account.id, path);
    }
    assert.equal(path, "/api/v1/chat");
    assert.equal(new URL(request.url()).searchParams.get("format"), controls.prototype ? "prototype" : "parts-v1");
    assert.equal(request.method(), "POST");
    assert.ok(request.headers().authorization);
    const body = request.postDataJSON();
    requests.push(body);
    if (controls.respond) return controls.respond(route, body);
    const selected = body.snapshot_id === snapshotId;
    return route.fulfill({ headers, json: {
      language: body.language, outcome: selected ? "answered" : "insufficient_knowledge",
      answer: selected ? `${answer[body.language]}\n\n${approvedPassage}` : logged[body.language],
      approved_passage: selected ? approvedPassage : null,
      claims: selected ? [{ kind: "conditional_interpretation", target: { topic: "planet_in_house", planet: "Moon", house: 5 },
        text: answer[body.language], conditional: true, citation_id: fixtureId }] : [],
      citations: selected ? [citation] : [], disclaimer: null, evaluated_at: null,
      snapshot: selected ? { snapshot_id: snapshotId, time_certainty: "approximate", is_current_profile_revision: true } : null,
    } });
  });
  return controls;
}

for (const locale of ["en", "ne"]) {
  test(`connected composition ${locale}`, {
    skip: process.env.KUNDALI_COMPOSITION_TEST !== "1", timeout: 60_000,
  }, async () => {
    const { groundedChat: chat, userWorkspace: workspace } = labels(locale);
    const ne = locale === "ne";
    const browser = await chromium.launch();
    try {
      const page = await browser.newPage({
        viewport: { width: ne ? 390 : 1440, height: 960 },
        reducedMotion: ne ? "reduce" : "no-preference",
      });
      const errors = [];
      page.on("pageerror", error => errors.push(error.name));
      const controls = await mockApi(page, { ...profile, time_certainty: "exact" });
      controls.prototype = true;
      controls.respond = async (route, body) => {
        const result = await fetch("http://127.0.0.1:8419/api/v1/chat?format=prototype", {
          method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body),
        });
        assert.equal(result.status, 200);
        return route.fulfill({ headers, json: await result.json() });
      };
      await page.goto(origin + "/user?lang=" + locale);
      await openAssistantFromChart(page, workspace, chat);
      await page.evaluate(() => {
        new MutationObserver(() => {
          const stable = document.querySelector(".chat-answer .sr-only");
          if (stable) window.composedCopy = stable.textContent;
        }).observe(document.body, { childList: true, subtree: true });
      });
      const input = page.locator("#chat-question");
      await input.fill(ne ? "मेरो कन्या राशिमा बुधको अर्थ के हो?" : "What does my Mercury in Virgo mean?");
      await input.press("Enter");
      const expected = ne ? "तपाईंको कुण्डलीमा बुध कन्या राशिमा छ।" : "In your chart, Mercury is in Virgo.";
      await page.locator(".chat-answer").filter({ hasText: expected }).waitFor();
      await page.locator(".chat-skip").waitFor({ state: "detached" });
      assert.equal(await page.locator(".chat-answer").innerText(), expected);
      if (!ne) assert.equal(await page.evaluate(() => window.composedCopy), expected);
      await page.locator(".chat-passage").filter({
        hasText: ne ? "परीक्षणका लागि परम्परा 1 को विवरण।" : "Synthetic account from school 1.",
      }).waitFor();
      await page.locator(".chat-evidence summary").click();
      assert.equal(await page.locator(".chat-evidence code").innerText(), "synthetic@1/fixture-1@1");
      assert.equal(controls.requests.length, 1);
      assert.deepEqual(errors, []);
    } finally {
      await browser.close();
    }
  });

  test(`personalized Assistant (${locale})`, {
    skip: !process.env.KUNDALI_MOCK_READINGS, timeout: 90_000,
  }, async () => {
    const { groundedChat: chat, userWorkspace: workspace } = labels(locale);
    const payload = JSON.parse(readFileSync(resolve(process.env.KUNDALI_MOCK_READINGS,
      `moon-${locale}.json`), "utf8"));
    const browser = await chromium.launch();
    try {
      const page = await browser.newPage({ viewport: { width: locale === "ne" ? 390 : 1366, height: 900 },
        reducedMotion: "reduce" });
      const controls = await mockApi(page, { ...profile, time_certainty: "exact" });
      assert.equal(payload.explanations.length, 3);
      const omitted = payload.explanations.splice(1, 1)[0];
      controls.respond = route => route.fulfill({ headers, json: payload });
      await page.goto(`${origin}/user?lang=${locale}`, { waitUntil: "domcontentloaded" });
      await openAssistantFromChart(page, workspace, chat);
      const composer = page.getByLabel(chat.question, { exact: true });
      await composer.fill(locale === "en" ?
        "What does my Moon in Aries mean? What does my Moon in Ashwini mean? What does my Moon in Ashwini pada 1 mean?" :
        "मेरो चन्द्रमाको राशिको अर्थ के हो? मेरो चन्द्र अश्विनीको अर्थ के हो? मेरो चन्द्र अश्विनी पहिलो चरणको अर्थ के हो?");
      await composer.press("Enter");
      const parts = page.getByRole("list", { name: chat.answerParts, exact: true }).locator(":scope > li");
      await parts.nth(2).waitFor();
      for (const [i, part] of payload.parts.entries()) {
        const row = parts.nth(i);
        const reading = payload.explanations.find(item => item.part_id === part.id);
        await row.getByText(part.approved_passage, { exact: true }).waitFor();
        await row.getByText(reading ? chat.generatedExplanation : chat.generationFallback, { exact: true }).waitFor();
        if (reading) {
          await row.getByText(reading.explanation, { exact: true }).waitFor();
          await row.getByText(reading.caveat, { exact: true }).waitFor();
        }
        await row.getByText(chat.sources, { exact: true }).press("Enter");
        await row.getByText(part.citation.citation_id, { exact: true }).waitFor();
      }
      assert.equal(await page.getByText(omitted.explanation).count(), 0);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    } finally { await browser.close(); }
  });

  test(`compound assistant and selected reviews (${locale})`, { timeout: 90_000 }, async () => {
    const { groundedChat: chat, userWorkspace: workspace, userReviews: reviews } = labels(locale);
    const browser = await chromium.launch();
    try {
      const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, reducedMotion: "reduce" });
      const controls = await mockApi(page);
      const source = (target, passage, id) => ({
        ...citation, citation_id: id, applicability: target,
        content_sha256: createHash("sha256").update(passage).digest("hex"),
      });
      const generalTarget = { topic: "planet_general", planet: "Moon" };
      const chartTarget = { topic: "planet_in_house", planet: "Moon", house: 5 };
      const houseSource = "browser-house@1/moon@1";
      const generalText = locale === "en" ? "Traditional explanation" : "परम्परागत व्याख्या";
      const chartPassage = "A separate synthetic passage with  two spaces.";
      const generalReview = { kind: "general_explanation", target: generalTarget, citation_id: fixtureId };
      const chartReview = { kind: "conditional_interpretation", citation_id: houseSource,
        basis: { kind: "chart_fact", fact_id: "f_moon", target: chartTarget, certainty: "approximate" } };
      const missingText = locale === "en" ? "No suitable passage." : "उपयुक्त स्रोत भेटिएन।";
      const payload = {
        format: "parts-v1", language: locale, outcome: "partial", disclaimer: chat.disclaimer,
        fallback_code: null, message: null,
        parts: [
          { id: "part-1", disposition: "supported", snapshot: null, evaluated_at: null,
            claim: { ...generalReview, text: generalText, conditional: false },
            citation: source(generalTarget, approvedPassage, fixtureId), approved_passage: approvedPassage,
            reviewable_claim: generalReview },
          { id: "part-2", disposition: "supported", evaluated_at: null,
            snapshot: { snapshot_id: snapshotId, time_certainty: "approximate", is_current_profile_revision: false },
            claim: { kind: chartReview.kind, target: chartTarget, text: answer[locale], conditional: true, citation_id: houseSource },
            citation: source(chartTarget, chartPassage, houseSource), approved_passage: chartPassage,
            reviewable_claim: chartReview },
          { id: "part-3", disposition: "unavailable", reason: "insufficient_knowledge", message: missingText },
        ],
      };
      controls.respond = route => route.fulfill({ headers, json: payload });
      await page.goto(`${origin}/user?lang=${locale}`, { waitUntil: "domcontentloaded" });
      const picker = await openAssistantFromChart(page, workspace, chat);
      const composer = page.getByLabel(chat.question, { exact: true });
      await composer.fill(locale === "en" ? "What is Moon? What does my Moon house mean? What is Venus?" :
        "चन्द्रमा के हो? मेरो Moon भावको अर्थ के हो? शुक्र के हो?");
      await composer.press("Enter");
      const parts = page.getByRole("list", { name: chat.answerParts, exact: true });
      await parts.waitFor();
      assert.equal(await parts.locator(":scope > li").count(), 3);
      await page.getByRole("heading", { name: chat.partialAnswer, exact: true }).waitFor();
      const cited = parts.locator('[data-disposition="supported"]');
      await parts.getByText(missingText, { exact: true }).waitFor();
      assert.equal(await parts.locator('[data-disposition="unavailable"] button').count(), 0);
      for (const [index, text] of [approvedPassage, chartPassage].entries()) {
        const part = cited.nth(index);
        const excerpt = part.locator('.chat-passage p:last-child[lang="en"]');
        assert.equal(await excerpt.isVisible(), true);
        assert.equal(await part.locator("details[open]").count(), 0);
        assert.equal(await excerpt.textContent(), text);
        await part.getByText(chat.sources, { exact: true }).press("Enter");
        await part.getByText(chat.sourceLanguages.en, { exact: true }).waitFor();
      }
      await cited.nth(1).getByText(chat.conditional, { exact: true }).waitFor();
      await cited.nth(1).getByText(chat.historical, { exact: true }).waitFor();
      assert.equal(await cited.nth(0).getByText(chat.historical, { exact: true }).count(), 0);
      if (shots) await parts.screenshot({ path: resolve(shots, `compound-${locale}-1440.png`) });
      await page.setViewportSize({ width: 320, height: 900 });
      await page.evaluate(() => document.fonts.ready);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      await page.addScriptTag({ path: axePath });
      const violations = await page.evaluate(async () => (await window.axe.run(".grounded-chat", {
        runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21aa"] },
      })).violations.map(({ id, nodes }) => ({ id, targets: nodes.map(({ target }) => target) })));
      assert.deepEqual(violations, []);
      if (shots) await parts.screenshot({ path: resolve(shots, `compound-${locale}-320.png`) });

      for (const index of [1, 0]) {
        const part = cited.nth(index);
        const trigger = part.getByRole("button", { name: reviews.requestReview, exact: true });
        await trigger.press("Enter");
        const form = part.getByRole("group", { name: reviews.submitTitle });
        assert.equal(await form.getByRole("heading").evaluate(node => document.activeElement === node), true);
        const submit = form.getByRole("button", { name: reviews.submitButton, exact: true });
        assert.equal(await submit.isDisabled(), true);
        await form.getByRole("checkbox").press("Space");
        await submit.press("Enter");
        const receipt = part.getByRole("status").filter({ hasText: reviews.submittedSuccess });
        await receipt.waitFor();
        assert.equal(await receipt.evaluate(node => document.activeElement === node), true);
        assert.equal(await trigger.count(), 0);
      }
      assert.deepEqual(controls.reviews.map(({ snapshot_id, claim }) => ({ snapshot_id, claim })), [
        { snapshot_id: snapshotId, claim: chartReview }, { snapshot_id: null, claim: generalReview },
      ]);
      await composer.fill("What is Moon? What does my Moon house mean?");
      await composer.press("Enter");
      const latest = page.locator(".chat-reply").last();
      const chartTrigger = latest.locator('[data-disposition="supported"]').nth(1)
        .getByRole("button", { name: reviews.requestReview });
      await chartTrigger.click();
      await picker.selectOption("");
      assert.equal(await chartTrigger.count(), 0);
      assert.equal(await latest.getByRole("group", { name: reviews.submitTitle }).count(), 0);
      const explanation = locale === "en" ? "A synthetic explanation." : "परीक्षणको व्याख्या।";
      const part = { ...payload.parts[0], citation: { ...payload.parts[0].citation, language: locale } };
      const generated = { ...payload, outcome: "answered", parts: [part], generation: "generated",
        explanation, caveat: null };
      controls.respond = route => route.fulfill({ headers, json: generated });
      await page.setViewportSize({ width: 320, height: 720 });
      await composer.fill("What is Moon?");
      await composer.press("Enter");
      await latest.getByText(chat.generatedExplanation, { exact: true }).waitFor();
      await latest.getByText(explanation, { exact: true }).waitFor();
      await latest.locator(".chat-passage").waitFor();
      await latest.locator(".chat-evidence summary").click();
      await latest.getByText(citation.title, { exact: true }).waitFor();
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
      controls.respond = route => route.fulfill({ headers, json: { ...generated, generation: "fallback", explanation: null } });
      await composer.fill("What is Moon?");
      await composer.press("Enter");
      await latest.getByText(chat.generationFallback, { exact: true }).waitFor();
      assert.equal(await latest.getByText(explanation, { exact: true }).count(), 0);
    } finally { await browser.close(); }
  });
}

for (const locale of ["en", "ne"]) {
  test(`chart overview with partial evidence (${locale})`, { timeout: 60_000 }, async () => {
    const { groundedChat: chat, userWorkspace: workspace } = labels(locale);
    const ne = locale === "ne";
    const browser = await chromium.launch();
    try {
      const page = await browser.newPage({ viewport: { width: ne ? 390 : 1440, height: 900 } });
      const controls = await mockApi(page);
      const errors = [];
      page.on("pageerror", error => errors.push(error.message));
      const line = ne ? "भाव 10 · मकर · ग्रहहरू शनि, केतु" : "House 10 · Capricorn · occupants Saturn, Ketu";
      const overview = { title: ne ? "पेसा" : "Career exploration", lines: [line],
        topic: { kind: "career", house: null, planet: null }, evaluated_at: "2026-12-13T01:00:00Z",
        snapshot: { snapshot_id: snapshotId, time_certainty: "approximate", is_current_profile_revision: true },
        method: "0.2.1 · lahiri · mean · whole_sign · vimshottari-v1 · 365.25 d/y",
        limitation: ne ? "पूर्ण बल जाँचिएको छैन।" : "Full strength is unverified." };
      controls.respond = route => route.fulfill({
        headers: { ...headers, "access-control-expose-headers": "X-Kundali-Context", "X-Kundali-Context": "synthetic_scope" },
        json: { format: "parts-v1", language: locale, outcome: "partial", overview,
          parts: [{ id: "part-1", disposition: "unavailable", reason: "insufficient_knowledge", message: logged[locale] }],
          disclaimer: "Fixture", message: null, fallback_code: null } });
      await page.goto(`${origin}/user?lang=${locale}`);
      await openAssistantFromChart(page, workspace, chat);
      const composer = page.getByLabel(chat.question, { exact: true });
      await composer.fill(chat.chartQuestions[1]);
      await composer.press("Enter");
      await page.getByText(line, { exact: true }).waitFor();
      await page.getByText(overview.limitation, { exact: true }).waitFor();
      await page.locator(".chat-conditional").first().waitFor();
      await page.getByText(logged[locale], { exact: true }).first().waitFor();
      await page.getByRole("button", { name: chat.nextRuler, exact: true }).press("Enter");
      assert.equal(await composer.inputValue(), chat.nextRuler);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
      assert.deepEqual(errors, []);
    } finally { await browser.close(); }
  });

  test(`contextual follow-ups and chart reset (${locale})`, { timeout: 90_000 }, async () => {
    const { groundedChat: chat, userWorkspace: workspace } = labels(locale);
    const ne = locale === "ne";
    const browser = await chromium.launch();
    try {
      const page = await browser.newPage({ viewport: { width: ne ? 390 : 1440, height: 900 } });
      const controls = await mockApi(page);
      const errors = [];
      page.on("pageerror", error => errors.push(error.message));
      const snapshot = { snapshot_id: snapshotId, time_certainty: "approximate", is_current_profile_revision: true };
      const questions = [ne ? "मेरो चन्द्रमा कुन राशिमा छ?" : "Where is my Moon?", chat.nextStar,
        ne ? "Mero Jupiter chai?" : "And Jupiter?", ne ? "In English" : "नेपालीमा"];
      const targets = [
        { topic: "planet_in_sign", planet: "Moon", sign: "Aries" },
        { topic: "nakshatra", body: "Moon", nakshatra: "Ashwini" },
        { topic: "nakshatra", body: "Jupiter", nakshatra: "Pushya" },
        { topic: "nakshatra", body: "Jupiter", nakshatra: "Pushya" },
      ];
      const text = ne ? ["चन्द्रमा मेष राशिमा छ।", "चन्द्रमा अश्विनी नक्षत्रमा छ।", "गुरु पुष्य नक्षत्रमा छ।", "Jupiter is in Pushya."]
        : ["Moon is in Aries.", "Moon is in Ashwini.", "Jupiter is in Pushya.", "गुरु पुष्य नक्षत्रमा छ।"];
      controls.respond = async (route, body) => {
        const i = controls.requests.length - 1;
        const target = targets[i];
        const parts = target ? [{ id: "part-1", disposition: "supported", snapshot, evaluated_at: null,
          approved_passage: null, citation: null, claim: { kind: "chart_fact", target, conditional: true,
            text: text[i], citation_id: null }, reviewable_claim: { kind: "chart_fact", target,
              certainty: "approximate", fact_id: i < 2 ? "f_moon" : "f_jupiter" } }] : [];
        await route.fulfill({ headers: { ...headers, "access-control-expose-headers": "X-Kundali-Context",
          "X-Kundali-Context": `synthetic_${i}` }, json: { format: "parts-v1", language: body.language,
          outcome: target ? "answered" : "fallback", parts, disclaimer: "Fixture",
          message: target ? null : "Which planet?", fallback_code: target ? null : "unsupported_request" } });
      };
      await page.goto(`${origin}/user?lang=${locale}`);
      const picker = await openAssistantFromChart(page, workspace, chat);
      const composer = page.getByLabel(chat.question, { exact: true });
      for (const [i, question] of questions.entries()) {
        if (i === 1) await page.getByRole("button", { name: question, exact: true }).press("Enter");
        else await composer.fill(question);
        await composer.press("Enter");
        await page.getByText(text[i], { exact: true }).first().waitFor();
        assert.deepEqual(controls.requests[i], { question, language: i === 3 ? (ne ? "en" : "ne") : locale,
          snapshot_id: snapshotId, ...(i ? { context_token: `synthetic_${i - 1}` } : {}) });
      }
      await picker.selectOption("");
      await picker.selectOption(snapshotId);
      await composer.fill(chat.nextStar);
      await composer.press("Enter");
      await page.getByText("Which planet?", { exact: true }).waitFor();
      assert.equal(controls.requests[4].context_token, undefined);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
      assert.deepEqual(errors, []);
    } finally { await browser.close(); }
  });

  test(`chart tools on the unsaved Assistant (${locale})`, { timeout: 60_000 }, async () => {
    const { groundedChat: chat, userWorkspace: workspace } = labels(locale);
    const ne = locale === "ne";
    const browser = await chromium.launch();
    try {
      const page = await browser.newPage({ viewport: { width: ne ? 375 : 1440, height: 900 } });
      const errors = [];
      page.on("pageerror", error => errors.push(error.message));
      const controls = await mockApi(page);
      const summary = ne ? "१० औँ भावमा Saturn र Ketu छन्।" : "House 10 contains Saturn, Ketu.";
      const snapshot = { snapshot_id: snapshotId, time_certainty: "approximate", is_current_profile_revision: true };
      const base = { language: locale, disclaimer: "Synthetic fixture" };
      const signs = [["Sun", "Taurus"], ["Moon", "Aries"]];
      const parts = signs.map(([planet, sign], index) => {
        const target = { topic: "planet_in_sign", planet, sign };
        return { id: `part-${index + 1}`, disposition: "supported", snapshot, evaluated_at: null,
          approved_passage: null, citation: null, claim: { kind: "chart_fact", target, conditional: true,
            text: ne ? `${planet} ${sign} राशिमा छ।` : `${planet} is in ${sign}.`, citation_id: null },
          reviewable_claim: { kind: "chart_fact", target, certainty: "approximate", fact_id: `f_${planet.toLowerCase()}` } };
      });
      const unsupported = ne ? "ग्रहको पूर्ण बल उपलब्ध छैन।" : "Full strength is unavailable.";
      const responses = [
        { ...base, calculation: "get_house_details", outcome: "answered", snapshot, answer: summary,
          approved_passage: null, evaluated_at: null, claims: [], citations: [], reviewable_claim: null },
        { ...base, format: "parts-v1", outcome: "answered", parts, fallback_code: null, message: null },
        { ...base, format: "parts-v1", outcome: "fallback", parts: [], fallback_code: "unsupported_request", message: unsupported },
      ];
      controls.respond = route => route.fulfill({ headers, json: responses.shift() });
      await page.goto(`${origin}/user?lang=${locale}`, { waitUntil: "domcontentloaded" });
      await openAssistantFromChart(page, workspace, chat);
      const composer = page.getByLabel(chat.question, { exact: true });
      const send = async question => { await composer.fill(question); await composer.press("Enter"); };
      await send(ne ? "मेरो दशौँ भावमा कुन ग्रहहरू छन्?" : "Which planets are in my tenth house?");
      await page.getByText(summary, { exact: true }).waitFor();
      await page.getByRole("heading", { name: chat.calculatedFact, exact: true }).waitFor();
      await send(ne ? "मेरो सूर्य कुन राशिमा छ र मेरो चन्द्रमा कुन राशिमा छ?" : "Compare my Sun and Moon placements.");
      const group = page.getByRole("list", { name: chat.answerParts, exact: true });
      for (const part of parts) await group.getByText(part.claim.text, { exact: true }).waitFor();
      await send(ne ? "मेरो गुरुको पूर्ण बल कति छ?" : "How strong is my Jupiter?");
      await page.getByText(unsupported, { exact: true }).waitFor();
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
      assert.deepEqual(errors, []);
    } finally { await browser.close(); }
  });
}

async function openAssistantFromChart(page, workspace, chat) {
  await page.getByRole("button", { name: workspace.calculateChart, exact: true })
    .or(page.getByRole("button", { name: workspace.moonWindow.calculate, exact: true })).click();
  await page.locator("main").getByRole("link", { name: chat.title, exact: true }).click();
  const picker = page.getByLabel(chat.context, { exact: true });
  await picker.waitFor();
  assert.equal(await picker.inputValue(), snapshotId);
  return picker;
}

for (const engine of [chromium, webkit]) {
  for (const locale of ["en", "ne"]) {
    test(`saved conversations ${engine.name()} ${locale}`, { timeout: 90_000 }, async () => {
      const { groundedChat: chat, userWorkspace: workspace, userReviews: reviews } = labels(locale);
      const t = chat.saved;
      const browser = await engine.launch();
      try {
        const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, reducedMotion: "reduce" });
        const controls = await mockApi(page);
        const items = new Map();
        const creation = [];
        const submissions = [];
        const initialTime = "2026-12-10T10:10:00Z";
        const target = { topic: "planet_general", planet: "Moon" };
        const claim = { kind: "general_explanation", target, citation_id: fixtureId };
        const question = locale === "ne" ? "चन्द्रमा के हो?" : "What is Moon?";
        const title = locale === "ne" ? "परीक्षणको संवाद" : "Synthetic private conversation";
        const chartTitle = locale === "ne" ? "परीक्षणको कुण्डली" : "Synthetic historical chart";
        const renamed = locale === "ne" ? "बदलिएको शीर्षक" : "Renamed synthetic conversation";
        let withdrawn = false;
        let delayRead = null;
        controls.conversations = async (route, accountId, path) => {
          const request = route.request();
          assert.ok(request.headers().authorization);
          const method = request.method();
          const [, , , , id, leaf] = path.split("/");
          const fulfill = (json, status = 200) => route.fulfill({ headers, json, status });
          if (!id && method === "GET") {
            return fulfill({ items: accountId === user.id ? Array.from(items.values(), ({ metadata }) => metadata) : [],
              next_offset: null, retention_days: 30 });
          }
          assert.equal(accountId, user.id);
          if (!id && method === "POST") {
            const body = request.postDataJSON();
            creation.push(body);
            const metadata = { id: randomUUID(), title: body.title, scope: body.scope, snapshot_id: body.snapshot_id,
              snapshot_revision: body.snapshot_id ? 2 : null, time_certainty: body.snapshot_id ? "approximate" : null,
              is_current_profile_revision: body.snapshot_id ? false : null, revision: 1, turn_count: 0,
              created_at: initialTime, updated_at: initialTime, expires_at: "2027-01-09T10:10:00Z" };
            items.set(metadata.id, { metadata, history: [] });
            return fulfill(metadata, 201);
          }
          const entry = items.get(id);
          if (!entry) return fulfill({ detail: "Item not found" }, 404);
          if (leaf === "turns" && method === "GET") {
            if (delayRead) {
              const { started, release } = delayRead;
              started.resolve();
              await release.promise;
            }
            return fulfill({ conversation: entry.metadata, before: null,
              items: entry.history.map((turn) => ({ ...turn, response: withdrawn ? null : turn.response })) }).catch(() => {});
          }
          if (leaf === "turns" && method === "POST") {
            const body = request.postDataJSON();
            assert.equal(body.expected_revision, entry.metadata.revision);
            assert.match(body.request_id, /^[0-9a-f-]{36}$/);
            submissions.push(body);
            entry.metadata.revision++;
            entry.metadata.turn_count++;
            const turn = { id: randomUUID(), position: entry.metadata.turn_count, created_at: initialTime,
              question: body.question ?? "What is Moon?", language: body.language, follow_up: !!body.follow_up,
              response: { format: "parts-v1", language: body.language, outcome: "answered", disclaimer: chat.disclaimer,
                message: null, fallback_code: null, parts: [{ id: "part-1", disposition: "supported", snapshot: null,
                  evaluated_at: null, claim: { ...claim, text: "Synthetic explanation", conditional: false },
                  citation: { ...citation, applicability: target, content_sha256: createHash("sha256").update(approvedPassage).digest("hex") },
                  approved_passage: approvedPassage, reviewable_claim: claim }] } };
            entry.history.push(turn);
            return fulfill({ conversation: entry.metadata, turn, transient_response: null });
          }
          if (method === "PATCH") {
            const body = request.postDataJSON();
            assert.equal(body.expected_revision, entry.metadata.revision);
            entry.metadata.title = body.title;
            entry.metadata.revision++;
            return fulfill(entry.metadata);
          }
          assert.equal(method, "DELETE");
          items.delete(id);
          return route.fulfill({ status: 204, headers });
        };

        await page.goto(`${origin}/user?lang=${locale}`, { waitUntil: "domcontentloaded" });
        const statelessChart = await openAssistantFromChart(page, workspace, chat);
        const composer = page.getByLabel(chat.question, { exact: true });
        const button = (name) => page.getByRole("button", { name, exact: true });
        const conversation = (name) => page.locator(".chat-saved-list button").filter({ hasText: name });
        await button(t.history).press("Enter");
        await page.getByText(t.empty, { exact: true }).waitFor();
        const titleInput = page.getByLabel(t.title, { exact: true });
        const scope = page.getByLabel(t.scope, { exact: true });
        const checkbox = page.getByRole("checkbox", { name: t.consent, exact: true });
        async function create(title, selected = "") {
          await button(t.new).press("Enter");
          assert.equal(await titleInput.evaluate((field) => field === document.activeElement), true);
          await titleInput.fill(title);
          assert.equal(await button(t.create).isDisabled(), true);
          await scope.selectOption(selected);
          await checkbox.press("Space");
          await button(t.create).press("Enter");
          await conversation(title).waitFor();
          assert.equal(await conversation(title).getAttribute("aria-current"), "true");
        }
        await create(title);
        assert.deepEqual(creation[0], { title, scope: "general", snapshot_id: null, confirm_storage: true });
        assert.equal(await statelessChart.count(), 0);
        await composer.fill(question);
        await composer.press("Enter");
        await button(t.followUp).first().waitFor();
        await page.getByText(chat.sources, { exact: true }).press("Enter");
        assert.equal(await page.locator('.chat-passage p:last-child[lang="en"]').textContent(), approvedPassage);
        await button(reviews.requestReview).waitFor();
        await button(t.followUp).first().press("Enter");
        await page.locator(".chat-turn").nth(1).waitFor();
        const [general] = items.values();
        assert.deepEqual(submissions[1].follow_up, { turn_id: general.history[0].id, part_id: "part-1" });
        assert.equal("question" in submissions[1], false);
        await button(t.rename).press("Enter");
        await titleInput.fill(renamed);
        await button(t.saveName).press("Enter");
        await conversation(renamed).waitFor();

        await create(chartTitle, snapshotId);
        assert.equal(creation[1].snapshot_id, snapshotId);
        assert.equal(creation[1].scope, "chart");
        await page.getByText(chat.historical, { exact: true }).waitFor();
        withdrawn = true;
        await conversation(renamed).press("Enter");
        await page.getByText(t.unavailableAnswer, { exact: true }).first().waitFor();
        assert.equal(await page.getByText(approvedPassage, { exact: true }).count(), 0);
        assert.equal(await button(t.followUp).count(), 0);
        if (locale === "ne") assert.match(await page.locator(".chat-saved-current").textContent(), /जनवरी.*२०२७|२०२७.*जनवरी/);
        const capture = async (viewport) => {
          if (!shots) return;
          const path = resolve(shots, `saved-${engine.name()}-${locale}-${viewport}.png`);
          if (engine === webkit) await page.screenshot({ path, fullPage: true });
          else await page.locator(".grounded-chat").screenshot({ path });
        };
        await capture("desktop");

        const scale = await page.evaluate(() => innerWidth);
        await page.setViewportSize({ width: Math.round(320 * 1440 / scale), height: 900 });
        await page.evaluate(() => document.fonts.ready);
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= Math.ceil(visualViewport.width) + 1));
        await page.addScriptTag({ path: axePath });
        const violations = await page.evaluate(async () => (await window.axe.run(".grounded-chat", {
          runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21aa"] },
        })).violations.map(({ id }) => id));
        assert.deepEqual(violations, []);
        await capture("mobile");

        await button(t.remove).press("Enter");
        const confirmation = page.getByRole("group", { name: t.confirmRemove });
        await confirmation.waitFor();
        assert.equal(await confirmation.locator("p").evaluate((field) => field === document.activeElement), true);
        await confirmation.getByRole("button", { name: t.remove }).press("Enter");
        await conversation(renamed).waitFor({ state: "detached" });
        await statelessChart.waitFor();

        // Switch identities with a delayed history response in flight.
        delayRead = { started: Promise.withResolvers(), release: Promise.withResolvers() };
        await conversation(chartTitle).press("Enter");
        await delayRead.started.promise;
        await page.locator("summary").filter({ hasText: workspace.accountMenu }).click();
        await button(workspace.signOutButton).click();
        await composer.waitFor({ state: "detached" });
        delayRead.release.resolve();
        await page.locator('main a[href*="/login?"]').click();
        await page.locator("#login-email").fill("second-chat-browser@example.com");
        await page.locator("#login-password").fill("synthetic-password");
        await page.locator("form button[type=submit]").click();
        await composer.waitFor();
        if (!(await button(t.history).count())) await page.goto(`${origin}/user/assistant?lang=${locale}`);
        await button(t.history).press("Enter");
        await page.getByText(t.empty, { exact: true }).waitFor();
        assert.equal(await conversation(chartTitle).count(), 0);
        assert.equal(await page.locator(".chat-turn").count(), 0);
        assert.equal(await page.evaluate((privateTitle) => [localStorage, sessionStorage].some((store) =>
          Object.values(store).some((value) => value.includes(privateTitle))), chartTitle), false);
      } finally { await browser.close(); }
    });
  }
}

for (const locale of ["en", "ne"]) {
  test(`bilingual chat interaction and responsive layout (${locale})`, { timeout: 90_000 }, async () => {
    const { groundedChat: chat, userWorkspace: workspace } = labels(locale);
    const browser = await chromium.launch();
    try {
      const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, hasTouch: locale === "ne",
        reducedMotion: "reduce" });
      const errors = [];
      page.on("pageerror", (error) => errors.push(error.message));
      page.on("console", (message) => { if (message.type() === "error") errors.push(message.text()); });
      page.on("requestfailed", (request) => { if (request.failure()?.errorText !== "net::ERR_ABORTED") errors.push(request.failure()?.errorText); });
      const { requests } = await mockApi(page);
      await page.goto(origin + "/user/assistant", { waitUntil: "domcontentloaded" });
      const english = labels("en").groundedChat;
      await page.getByLabel(english.question, { exact: true }).waitFor();
      if (locale === "ne") await page.getByRole("button", { name: "नेपाली", exact: true }).click();
      const composer = page.getByLabel(chat.question, { exact: true });
      await page.getByRole("heading", { name: chat.welcome }).waitFor();
      if (evidence) {
        await page.addScriptTag({ path: axePath });
        const violations = await page.evaluate(async () => (await window.axe.run(".grounded-chat", {
          runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21aa"] },
        })).violations.map(item => ({ id: item.id, targets: item.nodes.map(node => node.target) })));
        writeFileSync(resolve(evidence, `axe-welcome-${locale}.json`), JSON.stringify(violations, null, 2));
        assert.deepEqual(violations, []);
      }
      if (shots) {
        await page.evaluate(() => document.fonts.ready);
        await page.screenshot({ path: resolve(shots, `welcome-${locale}-1440.png`), fullPage: true });
        await page.locator(".chat-composer").screenshot({ path: resolve(shots, `composer-${locale}.png`) });
      }
      await composer.fill(chat.generalQuestions[0]);
      await composer.dispatchEvent("keydown", { key: "Enter", isComposing: true, bubbles: true });
      assert.equal(requests.length, 0);
      await page.getByRole("button", { name: chat.generalQuestions[0], exact: true }).click();
      assert.equal(await composer.inputValue(), chat.generalQuestions[0]);
      await composer.press("Shift+Enter");
      assert.ok((await composer.inputValue()).includes("\n"));
      await composer.press("Enter");
      await page.getByText(logged[locale], { exact: true }).waitFor();
      await page.getByText(chat.nextSteps.insufficient_knowledge, { exact: true }).waitFor();
      assert.deepEqual(requests[0], { question: chat.generalQuestions[0], language: locale });
      await page.getByRole("link", { name: chat.addChart, exact: true }).click();
      await openAssistantFromChart(page, workspace, chat);
      await page.getByRole("button", { name: chat.chartQuestions[0], exact: true }).click();
      if (locale === "ne") await page.getByRole("button", { name: chat.send, exact: true }).tap();
      else await composer.press("Enter");
      await page.getByText(answer[locale], { exact: true }).waitFor();
      await page.getByText(chat.sources, { exact: true }).focus();
      await page.keyboard.press("Enter");
      await page.getByText(citation.title, { exact: true }).waitFor();
      const passage = page.locator('p[lang="en"]').filter({ hasText: "A synthetic paraphrase" });
      assert.equal(await passage.textContent(), approvedPassage);
      const response = page.locator(".chat-reply").filter({ has: passage });
      assert.equal(await response.getAttribute("lang"), locale);
      assert.equal(await page.locator("html").getAttribute("lang"), locale);
      assert.equal(await response.getByText(answer[locale], { exact: true }).count(), 1);
      await response.getByText(chat.approvedText, { exact: true }).waitFor();
      await response.getByText(chat.sourceLanguages.en, { exact: true }).waitFor();
      assert.deepEqual(requests[1], { question: chat.chartQuestions[0], language: locale, snapshot_id: snapshotId });
      await page.getByText(chat.conditional, { exact: true }).waitFor();
      for (const [width, height] of [[1440, 900], [768, 1024], [390, 844], [320, 700]]) {
        await page.setViewportSize({ width, height });
        await page.evaluate(() => document.fonts.ready);
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, `${locale} ${width}`);
        await composer.focus();
        const bounds = await composer.boundingBox();
        assert.ok(bounds && bounds.x >= 0 && bounds.x + bounds.width <= width);
        await composer.blur();
        await page.evaluate(() => window.scrollTo(0, 0));
        if (shots) {
          await page.screenshot({ path: resolve(shots, `assistant-${locale}-${width}.png`), fullPage: true });
        }
      }
      await page.setViewportSize({ width: 375, height: 410 });
      await composer.fill("<em>literal</em>");
      const send = page.getByRole("button", { name: chat.send, exact: true });
      await send.scrollIntoViewIfNeeded();
      assert.ok(await send.evaluate((button) => button.getBoundingClientRect().height >= 44));
      await send.click();
      await page.locator("main ol").getByText("<em>literal</em>", { exact: true }).waitFor();
      assert.equal(await page.locator("main ol em").count(), 0);
      await page.getByRole("button", { name: chat.clear, exact: true }).click();
      await page.getByRole("button", { name: chat.chartQuestions[0], exact: true }).waitFor();
      assert.equal(await page.getByText(answer[locale], { exact: false }).count(), 0);
      assert.deepEqual(errors, []);
    } finally {
      await browser.close();
    }
  });
}

test("pending context, rate limit, network failure, timeout, and account isolation", { timeout: 90_000 }, async () => {
  const { groundedChat: chat, userWorkspace: workspace } = labels("en");
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage();
    const controls = await mockApi(page);
    await page.goto(origin + "/user", { waitUntil: "domcontentloaded" });
    const picker = await openAssistantFromChart(page, workspace, chat);
    const composer = page.getByLabel(chat.question, { exact: true });
    const older = "Prior account's private fixture question";
    const [started, settled] = [Promise.withResolvers(), Promise.withResolvers()];
    const release = Promise.withResolvers();
    controls.respond = async (route) => {
      started.resolve();
      await release.promise;
      await route.fulfill({ headers, json: { language: "en", outcome: "insufficient_knowledge",
        answer: "Stale reply", claims: [], citations: [], disclaimer: null, evaluated_at: null, snapshot: null } }).catch(() => {});
      settled.resolve();
    };
    await composer.fill(older);
    await composer.press("Enter");
    await started.promise;
    await page.getByRole("button", { name: chat.sending, exact: true }).waitFor();
    await composer.press("Enter");
    await picker.selectOption("");
    await composer.fill("What is the Moon?");
    controls.respond = (route) => route.fulfill({ status: 429, headers, json: { detail: "hidden detail" } });
    await composer.press("Enter");
    await page.getByRole("alert").filter({ hasText: chat.errors.rateLimit }).waitFor();
    release.resolve();
    await settled.promise;
    assert.equal(controls.requests.length, 2);
    assert.equal(await page.getByText("Stale reply", { exact: true }).count(), 0);
    assert.equal(await composer.inputValue(), "What is the Moon?");
    controls.respond = (route) => route.abort("failed");
    await composer.press("Enter");
    await page.getByRole("alert").filter({ hasText: chat.errors.network }).waitFor();

    const timeoutStarted = Promise.withResolvers();
    const timeoutRelease = Promise.withResolvers();
    await page.clock.install();
    controls.respond = async (route) => {
      timeoutStarted.resolve();
      await timeoutRelease.promise;
      await route.abort("aborted").catch(() => {});
    };
    await composer.press("Enter");
    await timeoutStarted.promise;
    await page.clock.fastForward(15_100);
    await page.getByRole("alert").filter({ hasText: chat.errors.timeout }).waitFor();
    timeoutRelease.resolve();
    controls.respond = null;
    await composer.press("Enter");
    await page.getByText(logged.en, { exact: true }).waitFor();

    const logoutStarted = Promise.withResolvers();
    const logoutRelease = Promise.withResolvers();
    controls.respond = async (route) => {
      logoutStarted.resolve();
      await logoutRelease.promise;
      await route.abort("aborted").catch(() => {});
    };
    await composer.fill(older);
    await composer.press("Enter");
    await logoutStarted.promise;
    await page.locator("summary").filter({ hasText: workspace.accountMenu }).click();
    await page.getByRole("button", { name: workspace.signOutButton, exact: true }).click();
    await composer.waitFor({ state: "detached" });
    logoutRelease.resolve();
    await page.locator('main a[href*="/login?"]').click();
    await page.locator("#login-email").fill("second-chat-browser@example.com");
    await page.locator("#login-password").fill("synthetic-password");
    await page.locator("form button[type=submit]").click();
    await page.waitForURL(origin + "/user/assistant");
    await composer.waitFor();
    assert.equal(await composer.inputValue(), "");
    assert.equal(await picker.locator("option").count(), 1);
    assert.equal(await page.getByText(logged.en, { exact: true }).count(), 0);
    assert.equal(await page.evaluate((needle) => [localStorage, sessionStorage].some((store) =>
      Object.values(store).some((value) => value.includes(needle) || value.includes("What is the Moon?"))), older), false);

    const leavingStarted = Promise.withResolvers();
    const leavingRelease = Promise.withResolvers();
    controls.respond = async (route) => {
      leavingStarted.resolve();
      await leavingRelease.promise;
      await route.fulfill({ headers, json: {
        format: "parts-v1", language: "en", outcome: "unavailable", fallback_code: null, message: null,
        disclaimer: chat.disclaimer,
        parts: [{ id: "part-1", disposition: "unavailable", reason: "insufficient_knowledge", message: "Reply after leaving" }],
      } }).catch(() => {});
    };
    await composer.fill("What is Venus?");
    await composer.press("Enter");
    await leavingStarted.promise;
    await page.getByRole("link", { name: chat.addChart, exact: true }).click();
    await composer.waitFor({ state: "detached" });
    leavingRelease.resolve();
    await page.goto(origin + "/user/assistant", { waitUntil: "domcontentloaded" });
    await composer.waitFor();
    assert.equal(await page.getByText("Reply after leaving", { exact: true }).count(), 0);
  } finally {
    await browser.close();
  }
});

test("typed responses, exact evidence, and safe recovery presentations", { timeout: 90_000 }, async () => {
  const { groundedChat: chat, userWorkspace: workspace } = labels("en");
  const browser = await chromium.launch();
  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 900 },
      recordVideo: shots && evidence ? { dir: evidence, size: { width: 960, height: 600 } } : undefined });
    const page = await context.newPage();
    const controls = await mockApi(page, { ...profile, time_certainty: "exact" });
    await page.goto(origin + "/user", { waitUntil: "domcontentloaded" });
    const picker = await openAssistantFromChart(page, workspace, chat);
    const composer = page.getByLabel(chat.question, { exact: true });
    const dasha = { topic: "dasha", method: "vimshottari-v1", level: "AD", lord: "Moon", parent_lord: "Sun" };
    const placement = { topic: "planet_in_house", planet: "Moon", house: 5 };
    const evaluation = "2026-01-01T00:00:00Z";
    async function send(question, response) {
      controls.respond = (route, body) => route.fulfill({ headers, json: {
        language: body.language, claims: [], citations: [], disclaimer: null, evaluated_at: null,
        snapshot: body.snapshot_id ? { snapshot_id: body.snapshot_id, time_certainty: "exact", is_current_profile_revision: false } : null,
        ...response,
      } });
      await composer.fill(question);
      await composer.press("Enter");
      const reply = page.locator(".chat-reply").last();
      await reply.getByText(response.claims?.[0]?.text ?? response.answer, { exact: true }).waitFor();
      return reply;
    }
    for (const [kind, target, text] of [["chart_fact", placement, "Moon is in house 5."],
      ["dasha_fact", dasha, "The current Antardasha in this fixture is Moon."]]) {
      const reply = await send(text, { outcome: "answered", answer: text,
        claims: [{ kind, target, text, conditional: false, citation_id: null }],
        reviewable_claim: { kind, target, fact_id: "f_fixture", certainty: "exact",
          ...(kind === "dasha_fact" ? { period_id: "ad_fixture", evaluated_at: evaluation } : {}) },
        evaluated_at: kind === "dasha_fact" ? evaluation : null,
      });
      await reply.getByText(chat.claimKinds[kind], { exact: true }).waitFor();
      await reply.getByText(chat.historical, { exact: true }).waitFor();
      assert.equal(await reply.getByText("f_fixture", { exact: true }).count(), 1);
      if (shots) await reply.screenshot({ path: resolve(shots, `${kind}-en.png`) });
    }
    const long = "Approved fixture line.\n".repeat(52).trimEnd();
    const answerText = "Synthetic approved interpretation.";
    const reply = await send("What does the Moon placement mean?", { outcome: "answered", answer: `${answerText}\n\n${long}`,
      approved_passage: long, claims: [{ kind: "interpretation", target: placement, text: answerText, conditional: false, citation_id: fixtureId }],
      citations: [{ ...citation, title: "LongFixtureTitle".repeat(12) }],
    });
    await reply.getByText(chat.sources, { exact: true }).press("Enter");
    assert.equal(await reply.locator(".chat-passage p").last().textContent(), long);
    await page.setViewportSize({ width: 320, height: 790 });
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await page.addScriptTag({ path: axePath });
    const violations = await page.evaluate(async () => (await window.axe.run(".grounded-chat", {
      runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21aa"] },
    })).violations.map(item => ({ id: item.id, targets: item.nodes.map(node => node.target) })));
    if (evidence) writeFileSync(resolve(evidence, "axe-assistant.json"), JSON.stringify(violations, null, 2));
    assert.deepEqual(violations, []);
    await picker.selectOption("");
    assert.ok(await page.locator(".chat-turn").first().getByText(profile.label, { exact: false }).count());
    const generalTarget = { topic: "planet_general", planet: "Moon" };
    const general = await send(chat.generalQuestions[0], { outcome: "answered", answer: "Synthetic general explanation.",
      claims: [{ kind: "general_explanation", target: generalTarget, text: "Synthetic general explanation.", conditional: false, citation_id: fixtureId }],
      citations: [citation], approved_passage: approvedPassage,
    });
    await general.getByText(chat.claimKinds.general_explanation, { exact: true }).waitFor();
    for (const outcome of Object.keys(chat.outcomes)) {
      const response = await send("x".repeat(300), { outcome, answer: `Synthetic disposition: ${outcome}` });
      await response.getByText(chat.outcomes[outcome], { exact: true }).waitFor();
      if (chat.nextSteps[outcome]) await response.getByText(chat.nextSteps[outcome], { exact: true }).waitFor();
      assert.equal(await response.locator(".chat-passage").count(), 0);
      assert.equal(await response.locator("details").count(), 0);
      assert.equal(await response.getByRole("button").count(), 0);
      if (shots && ["unsupported_request", "restricted_request", "crisis_support"].includes(outcome)) {
        await response.screenshot({ path: resolve(shots, `${outcome}-en.png`) });
      }
    }
    controls.respond = route => route.fulfill({ headers, json: { invalid: true } });
    await composer.fill("Question with invalid response");
    await composer.press("Enter");
    await page.getByRole("alert").filter({ hasText: chat.errors.unavailable }).waitFor();
    assert.equal(await composer.inputValue(), "Question with invalid response");
    controls.respond = route => route.fulfill({ status: 401, headers, json: { detail: "Synthetic expired token" } });
    await composer.press("Enter");
    const sessionIssue = page.getByRole("alert").filter({ hasText: chat.errors.session });
    await sessionIssue.getByRole("link", { name: chat.errors.sessionLink }).waitFor();
    assert.equal(await composer.inputValue(), "Question with invalid response");
    await context.close();
    if (shots && evidence) await page.video().saveAs(resolve(shots, "assistant-interaction.webm"));
  } finally { await browser.close(); }
});

test("native 200 percent browser zoom in both assistant locales", { timeout: 60_000, skip: !evidence || !zoomExtension }, async () => {
  const context = await chromium.launchPersistentContext(resolve(evidence, "assistant-zoom-profile"), {
    channel: "chromium", headless: true, viewport: { width: 1440, height: 900 }, reducedMotion: "reduce",
    args: [`--disable-extensions-except=${zoomExtension}`, `--load-extension=${zoomExtension}`],
  });
  try {
    const worker = context.serviceWorkers()[0] ?? await context.waitForEvent("serviceworker");
    const page = context.pages()[0] ?? await context.newPage();
    await mockApi(page);
    const results = [];
    for (const locale of ["en", "ne"]) {
      const chat = labels(locale).groundedChat;
      await page.goto(`${origin}/user/assistant?lang=${locale}`, { waitUntil: "domcontentloaded" });
      await page.getByRole("heading", { name: chat.welcome }).waitFor();
      const zoom = await worker.evaluate(async site => {
        const tab = (await chrome.tabs.query({})).find(item => item.url?.startsWith(site));
        await chrome.tabs.setZoom(tab.id, 2);
        return chrome.tabs.getZoom(tab.id);
      }, origin);
      assert.equal(zoom, 2);
      await page.waitForFunction(() => devicePixelRatio === 2 && innerWidth <= 720);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      await page.getByLabel(chat.question, { exact: true }).focus();
      results.push({ locale, zoom, width: await page.evaluate(() => innerWidth) });
      if (shots) await page.screenshot({ path: resolve(shots, `assistant-zoom-${locale}.png`), fullPage: true });
    }
    writeFileSync(resolve(evidence, "assistant-zoom.json"), JSON.stringify(results, null, 2));
  } finally { await context.close(); }
});

for (const engine of [chromium, firefox, webkit]) {
  test(`${engine.name()} assistant smoke and direct-route transfer`, { timeout: 45_000, skip: !evidence }, async () => {
    const browser = await engine.launch();
    try {
      const page = await browser.newPage({ viewport: { width: 390, height: 844 }, reducedMotion: "reduce" });
      await mockApi(page);
      await page.goto(`${origin}/user/assistant?lang=ne`, { waitUntil: "domcontentloaded" });
      await page.getByRole("heading", { name: labels("ne").groundedChat.welcome }).waitFor();
      const metrics = await page.evaluate(() => {
        const assets = performance.getEntriesByType("resource");
        return { width: innerWidth, documentWidth: document.documentElement.scrollWidth,
          encodedScript: assets.filter(entry => new URL(entry.name).pathname.endsWith(".js")).reduce((sum, entry) => sum + entry.encodedBodySize, 0),
          readyMs: performance.now(), saturnRequested: assets.some(entry => entry.name.includes("saturn-transparent")),
          motion: getComputedStyle(document.querySelector(".chat-welcome")).transform };
      });
      assert.ok(metrics.documentWidth <= metrics.width);
      assert.equal(metrics.saturnRequested, false);
      assert.equal(metrics.motion, "none");
      writeFileSync(resolve(evidence, `assistant-${engine.name()}-transfer.json`),
        JSON.stringify({ engine: engine.name(), ...metrics }, null, 2));
    } finally { await browser.close(); }
  });
}

test("unknown-time chart offers general suggestions and preserves backend abstentions", { timeout: 60_000 }, async () => {
  const { groundedChat: chat, userWorkspace: workspace } = labels("ne");
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ viewport: { width: 375, height: 812 }, hasTouch: true });
    const controls = await mockApi(page, { ...profile, time_certainty: "unknown", time_local: null });
    await page.goto(origin + "/user?lang=ne", { waitUntil: "domcontentloaded" });
    await openAssistantFromChart(page, workspace, chat);
    await page.getByText(chat.tipsUnknown, { exact: true }).waitFor();
    assert.equal(await page.getByRole("button", { name: chat.chartQuestions[0], exact: true }).count(), 0);
    assert.equal(await page.getByRole("button", { name: chat.chartQuestions[3], exact: true }).count(), 0);
    await page.getByRole("button", { name: chat.generalQuestions[0], exact: true }).waitFor();
    const composer = page.getByLabel(chat.question, { exact: true });
    const abstention = "जन्मसमय थाहा नभएकाले यो जानकारी दिन मिल्दैन।";
    controls.respond = (route, body) => route.fulfill({ headers, json: {
      language: body.language, outcome: "uncertain_birth_time", answer: abstention, claims: [], citations: [],
      disclaimer: null, evaluated_at: null,
      snapshot: { snapshot_id: snapshotId, time_certainty: "unknown", is_current_profile_revision: true },
    } });
    await composer.fill(chat.chartQuestions[0]);
    await page.getByRole("button", { name: chat.send, exact: true }).tap();
    await page.getByText(abstention, { exact: true }).waitFor();
    assert.equal(controls.requests[0].snapshot_id, snapshotId);
    assert.equal(await page.getByText(chat.sources, { exact: true }).count(), 0);
    if (shots) await page.screenshot({ path: resolve(shots, "uncertainty-ne.png"), fullPage: true });
  } finally {
    await browser.close();
  }
});
