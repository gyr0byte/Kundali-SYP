import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { mkdir, readFile } from "node:fs/promises";
import { resolve } from "node:path";
import { test } from "node:test";
import { chromium, webkit } from "playwright";

const origin = process.env.KUNDALI_CONTRIBUTIONS_ORIGIN ?? "http://127.0.0.1:3188";
const screenshots = process.env.KUNDALI_CONTRIBUTIONS_SCREENSHOTS;
if (screenshots) await mkdir(screenshots, { recursive: true });
const cors = { "access-control-allow-origin": origin, "access-control-allow-headers": "Authorization, Content-Type", "access-control-allow-methods": "GET, POST, PATCH, OPTIONS" };
const owner = "11111111-1111-4111-8111-111111111101";
const admin = "11111111-1111-4111-8111-111111111102";
const id = "22222222-2222-4222-8222-222222222201";
const reviewId = "33333333-3333-4333-8333-333333333301";
const decisionId = "33333333-3333-4333-8333-333333333302";
const now = "2026-12-10T10:00:00Z";
const ownerPath = "/astrologer/knowledge-contributions";
const editorPath = "/admin/knowledge/contributions";
const author = {
  attribution: "Synthetic contributor", credential_approved_at: now,
  terms_version: "academic-contribution-v1", scope: "restricted-academic-editorial-review",
};

async function messages(name, locale) {
  return JSON.parse(await readFile(new URL(`../src/i18n/${name}.${locale}.json`, import.meta.url), "utf8"));
}

for (const [engine, locale, width] of [[chromium, "en", 1440], [webkit, "ne", 320]]) {
  test(`contribution authoring and editorial workflow on ${engine.name()} (${locale})`, { timeout: 90_000 }, async () => {
    const [t, adminMessages, astrologerMessages] = await Promise.all([
      messages("contribution", locale), messages("admin", locale), messages("astrologer", locale),
    ]);
    const browser = await engine.launch();
    const errors = [];
    const revisions = [];
    const decisionPosts = [];
    let entry = null;
    const title = locale === "en" ? "Synthetic teaching note" : "काल्पनिक शैक्षिक लेख";
    const passage = locale === "en" ? "Traditional texts discuss the Moon in relation to memory." : "परम्परागत ग्रन्थमा चन्द्रलाई स्मृतिसँग जोडिन्छ।";
    const condition = locale === "en" ? "This is a traditional association used in general discussion." : "यो सम्बन्ध सामान्य परम्परागत चर्चामा मात्र लागू हुन्छ।";
    const feedback = locale === "en" ? "State the conditions more precisely." : "लागू हुने सर्त अझ स्पष्ट पार्नुहोस्।";
    const reviewText = "Private synthetic review text must stay in the review workspace.";
    const reviewRow = { review_id: reviewId, submission_reason: "user_requested", status: "verified", language: locale,
      evidence_scope: "general", evidence_schema_version: 1, evidence_sha256: "c".repeat(64), is_assigned_to_viewer: false,
      assigned_at: now, completed_at: now, created_at: now };

    const shot = (page, label) => screenshots && page.screenshot({ path: resolve(screenshots, `${engine.name()}-${locale}-${label}.png`), fullPage: true });
    const button = (page, name) => page.getByRole("button", { name, exact: true });
    const press = (page, name) => button(page, name).press("Enter");
    const checkReflow = (page) => page.evaluate(() => ({ document: document.documentElement.scrollWidth, width: innerWidth })).then((size) => assert.ok(size.document <= size.width, JSON.stringify(size)));

    async function open(role) {
      const page = await browser.newPage({ viewport: { width, height: 900 }, reducedMotion: "reduce" });
      page.setDefaultTimeout(12_000);
      page.on("pageerror", (error) => errors.push(error.message));
      await page.route(/^https?:/, (route) => new URL(route.request().url()).origin === origin ? route.continue() : route.abort("blockedbyclient"));
      await page.route("**/api/auth/refresh", (route) => {
        const exp = Math.floor(Date.now() / 1000) + 600;
        const sub = role === "admin" ? admin : owner;
        const token = `test.${Buffer.from(JSON.stringify({ sub, role, exp })).toString("base64url")}.signature`;
        return route.fulfill({ json: { authenticated: true, access_token: token, expires_at: exp * 1000,
          user: { id: sub, email: "authoring-test@example.invalid", role, language: "en", is_active: true, created_at: now } } });
      });
      await page.route("**/api/v1/**", async (route) => {
        const request = route.request();
        const url = new URL(request.url());
        const path = url.pathname.slice("/api/v1".length);
        const method = request.method();
        const respond = (json, status = 200) => route.fulfill({ headers: cors, json, status });
        if (method === "OPTIONS") return route.fulfill({ status: 204, headers: cors });
        assert.ok(request.headers().authorization?.startsWith("Bearer "));
        const summary = () => {
          if (!entry) return [];
          const { id, title, language, status, current_revision, version, updated_at } = entry;
          return [{ id, title, language, status, current_revision, version, updated_at }];
        };
        if (path === "/review/queue") {
          const items = url.searchParams.getAll("status").includes("verified") ? [reviewRow] : [];
          return respond({ items, total: items.length, limit: Number(url.searchParams.get("limit") ?? "20"), offset: 0 });
        }
        if (path === `/review/${reviewId}`) return respond({ ...reviewRow, evidence_available: true,
          evidence: { schema_version: 1, scope: "general", language: locale, conventions: null, facts: [], sources: [],
            claim: { kind: "general_explanation", target: { topic: "planet_general", planet: "Moon" },
              claim_text: reviewText, rendered_answer: reviewText, disclaimer: "Synthetic review", conditional: false, citation_id: null } },
          consent_withdrawn_at: null, evidence_purged_at: null,
          decision: { decision_id: decisionId, decision: "verified", reason_code: null, reviewer_note: "Private synthetic note.",
            proposed_text: null, evidence_schema_version: 1, evidence_sha256: reviewRow.evidence_sha256, decided_at: now,
            notes_redacted_at: null, decided_by_viewer: true } });
        if (path === ownerPath && method === "GET") return respond({ items: summary(), next_offset: null, author });
        if (path === `${ownerPath}/from-review` && method === "POST") {
          const body = request.postDataJSON();
          assert.deepEqual(Object.keys(body).sort(), ["content", "review_id", "standalone_confirmed"]);
          assert.equal(body.review_id, reviewId);
          assert.equal(body.standalone_confirmed, true);
          assert.ok(!JSON.stringify(body).includes(reviewText));
          const draft = body.content;
          assert.deepEqual(draft.applicability, { topic: "planet_in_house", planet: "Moon", house: 4 });
          assert.equal(draft.language, locale);
          assert.ok(!("owner_id" in draft));
          entry = { id, title: draft.title, language: draft.language, status: "draft", current_revision: 0,
            version: 1, updated_at: now, draft, latest: null, attribution_withdrawn_at: null };
          return respond(entry, 201);
        }
        if (path === `${ownerPath}/${id}` && method === "PATCH") {
          const { version, content } = request.postDataJSON();
          assert.equal(version, entry.version);
          entry = { ...entry, status: "draft", version: entry.version + 1, draft: content };
          return respond(entry);
        }
        if (path === `${ownerPath}/${id}`) return respond(entry);
        if (path === `${ownerPath}/${id}/submit`) {
          const body = request.postDataJSON();
          assert.equal(body.version, entry.version);
          assert.equal(body.attribution, author.attribution);
          assert.equal(body.terms_version, author.terms_version);
          for (const consent of ["original_authorship", "submission_rights", "scope_consent", "attribution_consent"]) assert.equal(body[consent], true);
          const digest = createHash("sha256").update(JSON.stringify(entry.draft)).digest("hex");
          const revision = { revision: revisions.length + 1, content: entry.draft,
            rights: { ...author, accepted_at: now, digest, original_authorship: true, submission_rights: true, scope_consent: true, attribution_consent: true }, editorial: null };
          revisions.push(revision);
          entry = { ...entry, status: "submitted", draft: null, latest: revision, current_revision: revision.revision, version: entry.version + 1 };
          return respond(entry);
        }
        if (path === `${ownerPath}/${id}/revisions`) return respond({ items: revisions.toReversed(), next_offset: null });
        if (path === `${ownerPath}/${id}/withdraw`) {
          assert.equal(request.postDataJSON().version, entry.version);
          entry = { ...entry, status: "withdrawn", version: entry.version + 1, attribution_withdrawn_at: now };
          return respond(entry);
        }
        if (path === editorPath) return respond({ items: entry?.status === "submitted" ? summary() : [], next_offset: null });
        if (path === `${editorPath}/accepted`) return respond({ items: entry?.status === "accepted" ? summary() : [], next_offset: null });
        if (path === `${editorPath}/accepted/${id}/revisions/${entry?.current_revision}` && entry.status === "accepted") {
          const revision = entry.latest;
          return respond({ revision, binding: { contribution_id: id, revision: revision.revision, digest: revision.rights.digest,
            language: revision.content.language, applicability: revision.content.applicability, attribution: author.attribution,
            credential_approved_at: now }, release_status: "unreleased",
          blockers: ["publication_permission_required", "publication_authorization_required", "tier1_lifecycle_unqualified"] });
        }
        if (path === `${editorPath}/${id}/revisions/${entry?.current_revision}` && entry.status === "submitted") return respond(entry.latest);
        if (path === `${editorPath}/${id}/decisions`) {
          const body = request.postDataJSON();
          decisionPosts.push(body);
          assert.equal(body.revision, entry.current_revision);
          assert.equal(body.digest, entry.latest.rights.digest);
          const revision = { ...entry.latest, editorial: { decision: body.decision, reason: body.reason, decided_at: now } };
          revisions[revision.revision - 1] = revision;
          entry = { ...entry, status: body.decision, latest: revision, version: entry.version + 1 };
          return respond(revision);
        }
        return respond({ items: [], total: 0, offset: 0, limit: 10 });
      });
      await page.goto(`${origin}/${role === "admin" ? "admin" : "astrologer"}`, { waitUntil: "domcontentloaded" });
      if (locale === "ne") await press(page, "नेपाली");
      return page;
    }

    try {
      const practitioner = await open("astrologer");
      await press(practitioner, astrologerMessages.tabCompleted);
      await press(practitioner, astrologerMessages.inspect);
      await press(practitioner, t.reviewStart);
      await practitioner.getByRole("heading", { name: t.reviewStart, exact: true }).waitFor();
      assert.equal(await practitioner.getByRole("textbox", { name: t.passage, exact: true }).inputValue(), "");
      assert.equal(await practitioner.getByText(reviewText, { exact: true }).count(), 0);
      await practitioner.getByLabel(t.title, { exact: true }).fill(title);
      await practitioner.getByLabel(t.passage, { exact: true }).fill(passage);
      await practitioner.getByRole("combobox", { name: t.topic, exact: true }).selectOption("planet_in_house");
      await practitioner.getByRole("combobox", { name: t.planet, exact: true }).selectOption("Moon");
      await practitioner.getByRole("combobox", { name: t.house, exact: true }).selectOption("4");
      await practitioner.getByLabel(t.limitations, { exact: true }).fill(condition);
      await press(practitioner, t.save);
      assert.equal(entry, null);
      await practitioner.getByRole("checkbox", { name: t.reviewConfirm, exact: true }).press("Space");
      await checkReflow(practitioner);
      await shot(practitioner, "draft-editor");
      await press(practitioner, t.save);

      async function submit() {
        for (const label of [t.original, t.permission, t.scopeConsent, t.creditConsent]) {
          await practitioner.getByRole("checkbox", { name: label, exact: true }).press("Space");
        }
        await press(practitioner, t.submit);
        await practitioner.getByText(t.sent, { exact: true }).waitFor();
      }
      await practitioner.getByText(author.attribution, { exact: true }).waitFor();
      await submit();

      const editor = await open("admin");
      if (width < 1024) await press(editor, adminMessages.menu);
      await press(editor, adminMessages.knowledgeLibrary);
      await press(editor, t.queue);
      await editor.getByRole("button", { name: new RegExp(title) }).press("Enter");
      await editor.getByText(passage, { exact: true }).waitFor();
      await checkReflow(editor);
      await shot(editor, "editorial-inspection");
      await editor.getByRole("combobox", { name: t.decision, exact: true }).selectOption("changes_requested");
      await press(editor, t.recordDecision);
      assert.equal(decisionPosts.length, 0);
      await editor.getByLabel(t.feedback, { exact: true }).fill(feedback);
      await press(editor, t.recordDecision);
      await editor.getByText(t.decisionSaved, { exact: true }).waitFor();

      await press(practitioner, t.back);
      await practitioner.getByRole("button", { name: new RegExp(title) }).press("Enter");
      await practitioner.getByText(feedback, { exact: true }).waitFor();
      await press(practitioner, t.revise);
      await practitioner.getByRole("textbox", { name: t.limitations, exact: true }).fill(`${condition} ${feedback}`);
      await press(practitioner, t.save);
      await submit();
      await press(editor, t.back);
      await press(editor, t.corpus);
      await press(editor, t.queue);
      await editor.getByRole("button", { name: new RegExp(title) }).press("Enter");
      await editor.getByRole("combobox", { name: t.decision, exact: true }).selectOption("accepted");
      await press(editor, t.recordDecision);
      await editor.getByText(t.decisionSaved, { exact: true }).waitFor();
      assert.deepEqual(decisionPosts.map(({ revision, decision }) => [revision, decision]), [[1, "changes_requested"], [2, "accepted"]]);

      await press(editor, t.candidates);
      await editor.getByRole("button", { name: new RegExp(title) }).press("Enter");
      for (const label of [t.unreleased, t.publication_permission_required,
        t.publication_authorization_required, t.tier1_lifecycle_unqualified]) {
        await editor.getByText(label, { exact: true }).waitFor();
      }
      assert.equal(await editor.getByRole("button", { name: /^(Publish|प्रकाशन गर्नुहोस्)$/ }).count(), 0);
      await checkReflow(editor);
      await shot(editor, "promotion-eligibility");

      await press(practitioner, t.back);
      await practitioner.getByRole("button", { name: new RegExp(title) }).press("Enter");
      await press(practitioner, t.history);
      const original = practitioner.locator("summary").filter({ hasText: t.revision.replace("{number}", new Intl.NumberFormat(locale).format(1)) });
      await original.press("Enter");
      await practitioner.getByText(feedback, { exact: true }).waitFor();
      assert.equal(revisions[0].content.limitations, condition);
      await press(practitioner, t.withdraw);
      await press(practitioner, `${t.confirm} · ${t.withdraw}`);
      await practitioner.getByText(t.withdrawalSaved, { exact: true }).waitFor();
      assert.equal(entry.status, "withdrawn");
      await press(editor, t.queue);
      await press(editor, t.candidates);
      await editor.getByText(t.emptyCandidates, { exact: true }).waitFor();
      assert.deepEqual(errors, []);
    } finally {
      await browser.close();
    }
  });
}
