import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { mkdir, readFile } from "node:fs/promises";
import { resolve } from "node:path";
import { test } from "node:test";
import { chromium, webkit } from "playwright";

const origin = process.env.KUNDALI_MODERATION_ORIGIN ?? "http://127.0.0.1:3185";
const shots = process.env.KUNDALI_MODERATION_SCREENSHOTS;
if (shots) await mkdir(shots, { recursive: true });
const cors = { "access-control-allow-origin": origin, "access-control-allow-headers": "Authorization, Content-Type" };
const owner = "11111111-1111-4111-8111-111111111101";
const admin = "11111111-1111-4111-8111-111111111102";
const reportId = "22222222-2222-4222-8222-222222222201";
const evidenceId = "22222222-2222-4222-8222-222222222202";
const conversation = "33333333-3333-4333-8333-333333333301";
const turnId = "33333333-3333-4333-8333-333333333302";
const now = "2026-12-10T10:00:00Z";
const expires = "2027-01-09T10:00:00Z";
const question = "What is Moon?";
const passage = "This synthetic glossary associates the Moon with reflection.";
const citationId = "synthetic-glossary@1/moon@1";
const content = createHash("sha256").update(passage).digest("hex");

function reply(locale) {
  const target = { topic: "planet_general", planet: "Moon" };
  return {
    format: "parts-v1", language: locale, outcome: "answered", fallback_code: null, message: null,
    disclaimer: "Synthetic reading",
    parts: [{
      id: "part-1", disposition: "supported", snapshot: null, evaluated_at: null, approved_passage: passage,
      claim: { kind: "general_explanation", target, conditional: false, citation_id: citationId,
        text: locale === "en" ? "Moon in traditional literature" : "परम्परागत साहित्यमा चन्द्रमा" },
      citation: { citation_id: citationId, source_version: 1, language: "en", tier: 2, title: "Synthetic glossary",
        author: null, edition: null, chapter: null, page: null, verse: null, attribution: "Synthetic author",
        applicability: target, content_sha256: content },
      reviewable_claim: { kind: "general_explanation", target, citation_id: citationId },
    }],
  };
}

for (const [engine, locale, saved] of [[chromium, "en", false], [webkit, "ne", true]]) {
  test(`moderation ${engine.name()} ${locale}`, { timeout: 90_000 }, async () => {
    const [t, a, messages] = await Promise.all([
      `moderation.${locale}`, `admin.${locale}`, locale,
    ].map(async (name) => JSON.parse(await readFile(new URL(`../src/i18n/${name}.json`, import.meta.url), "utf8"))));
    const browser = await engine.launch();
    const errors = [];
    const posted = [];
    let report = null;
    let staleOnce = true;
    const response = reply(locale);
    const evidence = { language: locale, answer: null, conditional: null, engine_version: null,
      citation: { citation_id: citationId, title: "Synthetic glossary", source_version: 1, language: "en", passage, content_sha256: content } };
    const savedMeta = { id: conversation, title: "Synthetic history", scope: "general", snapshot_id: null,
      snapshot_revision: null, is_current_profile_revision: null, time_certainty: null,
      revision: 2, turn_count: 1, expires_at: expires };
    const capture = (page, name) => shots && page.screenshot({ path: resolve(shots, `${engine.name()}-${locale}-${name}.png`) });
    async function open(role) {
      const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, reducedMotion: "reduce" });
      page.setDefaultTimeout(12_000);
      page.on("pageerror", (error) => errors.push(error.message));
      await page.route(/^https?:/, (route) => new URL(route.request().url()).origin === origin
        ? route.continue() : route.abort("blockedbyclient"));
      await page.route("**/api/auth/refresh", (route) => {
        const exp = Math.floor(Date.now() / 1000) + 600;
        const id = role === "admin" ? admin : owner;
        const token = `test.${Buffer.from(JSON.stringify({ sub: id, role, exp })).toString("base64url")}.signature`;
        return route.fulfill({ json: { authenticated: true, access_token: token, expires_at: exp * 1000,
          user: { id, email: "moderation-browser@example.test", role, language: "en", is_active: true, created_at: now } } });
      });
      await page.route("**/api/v1/**", async (route) => {
        const request = route.request();
        const url = new URL(request.url());
        const path = url.pathname.slice("/api/v1".length);
        const method = request.method();
        const respond = (json, status = 200) => route.fulfill({ headers: cors, json, status });
        if (method === "OPTIONS") return route.fulfill({ status: 204, headers: cors });
        assert.ok(request.headers().authorization?.startsWith("Bearer "));
        if (path === "/profiles") return respond({ items: [], total: 0, offset: 0, limit: 10 });
        if (path === "/chat") {
          assert.equal(request.postDataJSON().question, question);
          return respond(response);
        }
        if (path === "/conversations") return respond({ items: [savedMeta], next_offset: null, retention_days: 30 });
        if (path === `/conversations/${conversation}/turns`) return respond({
          conversation: savedMeta, before: null, items: [{ id: turnId, position: 1, question,
            language: locale, follow_up: false, response }],
        });
        if (path === "/reports/preview") {
          const preview = request.postDataJSON();
          assert.equal(preview.scope, "citation");
          assert.equal(preview.selection.kind, saved ? "saved" : "unsaved");
          assert.ok(!("question" in preview.selection));
          if (saved) assert.equal(preview.selection.turn_id, turnId);
          return respond({ scope: preview.scope, reason: preview.reason, evidence_state: "reconstructed",
            evidence, binding: "a".repeat(64), retention_days: 30 });
        }
        if (path === "/reports" && method === "POST") {
          const submission = request.postDataJSON();
          assert.equal(submission.consent_granted, true);
          assert.equal(submission.preview_binding, "a".repeat(64));
          posted.push(submission);
          report = { report_id: reportId, status: "submitted", scope: submission.scope, reason: submission.reason,
            revision: 1, created_at: now, expires_at: expires, confirmed_at: null, decided_at: null,
            withdrawn_at: null, decision_reason: null };
          return respond(report, 201);
        }
        if (path === "/reports" || path === "/admin/moderation") {
          const filter = url.searchParams.get("status");
          return respond({ items: report && (!filter || filter === report.status) ? [report] : [], next_offset: null });
        }
        if (path === `/reports/${reportId}` || path === `/admin/moderation/${reportId}`) {
          const withdrawn = report.status === "withdrawn";
          return respond({ ...report, evidence_state: withdrawn ? "withdrawn" : "reconstructed",
            evidence: withdrawn ? null : evidence, evidence_id: withdrawn ? null : evidenceId });
        }
        if (path === `/admin/moderation/${reportId}/decisions`) {
          const body = request.postDataJSON();
          assert.equal(body.expected_evidence_id, evidenceId);
          assert.equal(body.expected_revision, report.revision);
          if (staleOnce) { staleOnce = false; return respond({ detail: "report_stale" }, 409); }
          report = { ...report, status: body.decision, revision: report.revision + 1,
            confirmed_at: now, decided_at: now, decision_reason: body.reason };
          return respond(report);
        }
        if (path === `/reports/${reportId}/withdraw`) {
          assert.equal(request.postDataJSON().expected_revision, report.revision);
          report = { ...report, status: "withdrawn", revision: report.revision + 1, withdrawn_at: now };
          return respond(report);
        }
        return respond({ items: [], total: 0, offset: 0, limit: 10 });
      });
      return page;
    }
    try {
      const user = await open("user");
      await user.goto(`${origin}/user/assistant`, { waitUntil: "domcontentloaded" });
      await user.getByRole("button", { name: "Saved conversations", exact: true }).waitFor();
      if (locale === "ne") await user.getByRole("button", { name: "नेपाली", exact: true }).click();
      if (saved) {
        await user.getByRole("button", { name: messages.groundedChat.saved.history, exact: true }).press("Enter");
        await user.getByRole("button", { name: /Synthetic history/ }).press("Enter");
      } else {
        await user.locator("textarea").fill(question);
        await user.getByRole("button", { name: messages.groundedChat.send, exact: true }).press("Enter");
      }
      await user.getByRole("button", { name: t.reportCitation, exact: true }).press("Enter");
      const form = user.locator("form").filter({ has: user.getByRole("heading", { name: t.reportCitation }) });
      await form.getByRole("combobox").selectOption("irrelevant_citation");
      await form.getByRole("button", { name: t.preview, exact: true }).press("Enter");
      const submit = form.getByRole("button", { name: t.submit, exact: true });
      await submit.waitFor();
      assert.ok(await submit.isDisabled());
      assert.deepEqual(posted, []);
      await user.setViewportSize({ width: 390, height: 840 });
      await form.scrollIntoViewIfNeeded();
      if (shots) await form.screenshot({ path: resolve(shots, `${engine.name()}-${locale}-consent-mobile.png`) });
      assert.ok(await user.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      await form.getByLabel(t.consent, { exact: true }).check();
      await submit.press("Enter");
      await user.getByText(t.sent, { exact: false }).first().waitFor();
      assert.equal(posted.length, 1);

      const moderator = await open("admin");
      await moderator.goto(`${origin}/admin`, { waitUntil: "domcontentloaded" });
      await moderator.getByRole("button", { name: "Moderation", exact: true }).waitFor();
      if (locale === "ne") await moderator.getByRole("button", { name: "नेपाली", exact: true }).click();
      await moderator.getByRole("button", { name: a.moderation, exact: true }).press("Enter");
      await moderator.getByRole("button", { name: new RegExp(t.inspect) }).press("Enter");
      await moderator.getByRole("heading", { name: t.reportDetail, exact: true }).waitFor();
      async function moderate(value, reason) {
        const decisionForm = moderator.locator("form").filter({
          has: moderator.getByRole("button", { name: t.record, exact: true }),
        });
        await decisionForm.getByRole("combobox").nth(0).selectOption(value);
        await decisionForm.getByRole("combobox").nth(1).selectOption(reason);
        await moderator.getByRole("button", { name: t.record, exact: true }).press("Enter");
      }
      await capture(moderator, "moderation-desktop");
      await moderate("confirmed", "finding_recorded");
      await moderator.getByText(t.errors.stale, { exact: true }).waitFor();
      await moderator.getByRole("button", { name: t.reloadDetail, exact: true }).press("Enter");
      await moderate("confirmed", "finding_recorded");
      await moderator.getByText(t.decisionReasons.finding_recorded, { exact: false }).first().waitFor();
      await moderate("resolved", "addressed");
      await moderator.getByText(t.decisionReasons.addressed, { exact: false }).first().waitFor();
      await user.locator("#assistant-reports").getByRole("button", { name: t.refresh, exact: true }).press("Enter");
      await user.locator("#assistant-reports").getByRole("button", { name: new RegExp(t.inspect) }).press("Enter");
      await user.getByLabel(t.withdrawConsent, { exact: true }).check();
      await user.getByRole("button", { name: t.withdraw, exact: true }).press("Enter");
      await user.getByText(t.evidenceStates.withdrawn, { exact: true }).waitFor();
      assert.deepEqual(errors, []);
    } catch (error) {
      for (const [index, context] of browser.contexts().entries()) {
        const page = context.pages()[0];
        if (page) await capture(page, `failure-${index}`);
      }
      throw error;
    } finally {
      await browser.close();
    }
  });
}
