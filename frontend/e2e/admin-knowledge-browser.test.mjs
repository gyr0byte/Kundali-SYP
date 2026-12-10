import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { mkdir } from "node:fs/promises";
import path from "node:path";
import { chromium, webkit } from "playwright";
import { mockAcceptanceSignIn, signInWithAcceptanceFixture } from "./acceptance-fixtures.mjs";

const origin = process.env.KUNDALI_ADMIN_ORIGIN ?? "http://127.0.0.1:3102";
const screenshots = process.env.KUNDALI_ADMIN_KNOWLEDGE_SCREENSHOTS;
if (screenshots) await mkdir(screenshots, { recursive: true });

const axePath = createRequire(import.meta.url).resolve("axe-core/axe.min.js");
const browser = await (process.env.KUNDALI_ADMIN_BROWSER === "webkit" ? webkit : chromium).launch();
const uid = (n) => `22222222-2222-4222-8222-${String(n).padStart(12, "0")}`;
const admin1 = {
  id: uid(1),
  email: "editorial-admin-1@example.test",
  role: "admin",
  language: "en",
  is_active: true,
  created_at: "2026-11-26T07:43:12Z",
};
const shaA = "a".repeat(64);
const shaB = "b".repeat(64);
const citation = "fictional-jyotish@2/moon-fifth@2";
const button = (page, name) => page.getByRole("button", { name, exact: true });

function makeState() {
  const source = {
    source_id: "fictional-jyotish",
    version: 2,
    supersedes_version: 1,
    tier: 2,
    collection: "production",
    title: "Fictional Classical Jyotish",
    author: "Fictional Rishi",
    translator: "Fictional Translator",
    editor: null,
    edition: "1992 Annotated Edition",
    publisher: "Fictional Press",
    publication: "1992",
    language: "en",
    tradition: "Parashari",
    source_url: "https://example.invalid/source",
    artifact_url: "https://example.invalid/artifact",
    archive_id: "fictional-archive-2",
    retrieved_on: "2026-11-01",
    artifact_format: "pdf",
    selection: "Ch. 12",
    transcription: "Manual proofread UTF-8",
    artifact_sha256: shaA,
    content_sha256: shaA,
    manifest_sha256: shaA,
    rights_status: "public_domain_mark",
    rights: {
      status: "public_domain_mark",
      basis: "Public Domain Mark 1.0",
      holder_or_custodian: "Public Archive",
      evidence: ["https://example.invalid/rights"],
      attribution: "Fictional Classical Jyotish (1992 Annotated Edition)",
      jurisdictions: ["NP", "Global"],
      permitted_uses: ["reproduce", "redistribute", "adapt"],
      reviewed_on: "2026-11-01",
      review_reference: "MANIFEST-RIGHTS-001",
    },
    rights_clearance_status: "pending",
    rights_cleared_by: null,
    rights_cleared_at: null,
    rights_clearance_reference: null,
    enabled: false,
    publication_review: null,
    published_by: null,
    published_at: null,
    withdrawn_by: null,
    withdrawn_at: null,
    withdrawal_reason: null,
    chunk_count: 1,
  };

  const chunk = {
    citation_id: citation,
    source_id: "fictional-jyotish",
    source_version: 2,
    chunk_key: "moon-fifth",
    revision: 2,
    language: "en",
    topic: "planet_in_house",
    tradition: "Parashari",
    locator: { chapter: "12", page: "44", canvas: "p044", verse: "5", image_sha256: shaA },
    applicability: { topic: "planet_in_house", planet: "Moon", house: 5 },
    content: "Fictional synthetic verse regarding Chandra in the fifth bhava for reflection.",
    content_preview: "Fictional synthetic verse regarding Chandra in the fifth bhava for reflection.",
    content_sha256: shaB,
    editorial_status: "pending",
    editorial_review: null,
    editorial_reviewed_by: null,
    editorial_reviewed_at: null,
    safety_passed: true,
    active_display_approval: null,
  };

  const approvals = [];
  let imported = false;
  let forceUnavailable = false;
  let failStaleRightsOnce = true;
  let replaceBeforeExplanationReview = true;
  let predecessorEnabled = true;

  function explanationStatus(approval) {
    if (!source.enabled || !approval) return "ineligible";
    return approval.explanation_review_reference ? "reviewed" : "pending";
  }

  const supersededV1 = {
    ...source,
    version: 1,
    supersedes_version: null,
    enabled: false,
    rights_clearance_status: "cleared",
    rights_cleared_by: admin1.id,
    rights_cleared_at: "2026-11-20T08:00:00Z",
    rights_clearance_reference: "CLR-V1",
    published_by: admin1.id,
    published_at: "2026-11-21T08:00:00Z",
    publication_review: "PUB-V1",
    withdrawn_by: null,
    withdrawn_at: null,
    withdrawal_reason: null,
  };

  function computeSupersededV1() {
    const isRightsWithdrawn =
      supersededV1.rights_clearance_status === "withdrawn" ||
      supersededV1.rights_status === "excluded";
    return {
      ...supersededV1,
      readiness: {
        rights_cleared: !isRightsWithdrawn,
        editorial_approved_count: 1,
        editorial_pending_count: 0,
        editorial_rejected_count: 0,
        active_display_approval_count: 0,
        retrieval_eligible_count: 0,
        ready_on_publish_count: 0,
        has_newer_published_version: true,
        active_predecessor_version: null,
        active_predecessor_approval_count: 0,
        can_publish_lifecycle: false,
        can_publish_with_usable_passages: false,
        blockers: isRightsWithdrawn ? ["source_withdrawn"] : ["newer_version_published"],
      },
    };
  }

  function computeDetail() {
    const isRightsWithdrawn =
      source.rights_clearance_status === "withdrawn" || source.rights_status === "excluded";
    const isWithdrawn = isRightsWithdrawn || source.withdrawn_at !== null;
    const rightsCleared = !isWithdrawn && source.rights_clearance_status === "cleared";
    const editorialOk = chunk.editorial_status === "approved";
    const activeApp = approvals.find((a) => a.status === "active") ?? null;
    const readyOnPublish = rightsCleared && editorialOk && activeApp ? 1 : 0;
    const retrievalEligible = source.enabled ? readyOnPublish : 0;
    const activePred =
      !source.enabled && !isWithdrawn && predecessorEnabled ? 1 : null;
    const blockers = [];
    if (source.enabled) blockers.push("already_enabled");
    if (isWithdrawn) blockers.push("source_withdrawn");
    else if (!rightsCleared) blockers.push("rights_clearance_required");
    if (!editorialOk) blockers.push("no_editorial_approvals");
    if (readyOnPublish === 0) blockers.push("no_display_approvals");
    return {
      ...source,
      readiness: {
        rights_cleared: rightsCleared,
        editorial_approved_count: editorialOk ? 1 : 0,
        editorial_pending_count: chunk.editorial_status === "pending" ? 1 : 0,
        editorial_rejected_count: chunk.editorial_status === "rejected" ? 1 : 0,
        active_display_approval_count: activeApp ? 1 : 0,
        retrieval_eligible_count: retrievalEligible,
        ready_on_publish_count: readyOnPublish,
        has_newer_published_version: false,
        active_predecessor_version: activePred,
        active_predecessor_approval_count: activePred !== null ? 1 : 0,
        can_publish_lifecycle: !source.enabled && rightsCleared && editorialOk,
        can_publish_with_usable_passages: !source.enabled && rightsCleared && editorialOk && readyOnPublish > 0,
        blockers,
      },
    };
  }

  return {
    setUnavailable(val) {
      forceUnavailable = val;
    },
    setForceExpired(val) {
      this.forceExpired = val;
    },
    forceExpired: false,
    async handle(route, url, request) {
      if (this.forceExpired) {
        return route.fulfill({
          status: 401,
          json: { detail: "Session expired" },
        });
      }
      if (forceUnavailable) {
        return route.fulfill({
          status: 503,
          json: { detail: { code: "editorial_unavailable", message: "Editorial unavailable" } },
        });
      }
      const p = url.pathname;
      const limit = Number(url.searchParams.get("limit") ?? 20);
      const offset = Number(url.searchParams.get("offset") ?? 0);

      if (p === "/api/v1/admin/knowledge/sources" && request.method() === "GET") {
        const d = computeDetail();
        const items = imported
          ? [
              {
                ...source,
                editorial_approved_count: d.readiness.editorial_approved_count,
                active_display_approval_count: d.readiness.active_display_approval_count,
                retrieval_eligible_count: d.readiness.retrieval_eligible_count,
              },
              ...(predecessorEnabled
                ? []
                : [
                    {
                      ...supersededV1,
                      editorial_approved_count: 1,
                      active_display_approval_count: 0,
                      retrieval_eligible_count: 0,
                    },
                  ]),
            ]
          : [];
        return route.fulfill({ json: { items, total: items.length, limit, offset } });
      }
      if (p === "/api/v1/admin/knowledge/manifests/validate") {
        return route.fulfill({
          json: {
            source_id: source.source_id,
            version: source.version,
            supersedes_version: 1,
            tier: 2,
            collection: "production",
            title: source.title,
            author: source.author,
            translator: source.translator,
            edition: source.edition,
            language: "en",
            tradition: "Parashari",
            rights_status: source.rights_status,
            rights: source.rights,
            manifest_sha256: shaA,
            content_sha256: shaA,
            artifact_sha256: shaA,
            chunk_count: 1,
            identical_exists: false,
            conflict_reason: null,
            chunks: [
              {
                key: "moon-fifth",
                revision: 2,
                citation_id: citation,
                language: "en",
                topic: "planet_in_house",
                content_sha256: shaB,
                safety_passed: true,
              },
            ],
          },
        });
      }
      if (p === "/api/v1/admin/knowledge/manifests/import") {
        imported = true;
        return route.fulfill({
          status: 201,
          json: {
            source_id: source.source_id,
            version: source.version,
            chunk_count: 1,
            inserted: true,
            source: computeDetail(),
          },
        });
      }
      if (p === "/api/v1/admin/knowledge/sources/fictional-jyotish/1" && request.method() === "GET") {
        return route.fulfill({ json: computeSupersededV1() });
      }
      if (p === "/api/v1/admin/knowledge/sources/fictional-jyotish/2" && request.method() === "GET") {
        return route.fulfill({ json: computeDetail() });
      }
      if (p === "/api/v1/admin/knowledge/sources/fictional-jyotish/2/rights/clear") {
        if (failStaleRightsOnce) {
          failStaleRightsOnce = false;
          return route.fulfill({
            status: 422,
            json: { detail: { code: "digest_mismatch", message: "Stale manifest digest" } },
          });
        }
        const body = JSON.parse(request.postData());
        assert.ok(body.review_reference && body.review_reference !== "MANIFEST-RIGHTS-001");
        source.rights_clearance_status = "cleared";
        source.rights_cleared_by = admin1.id;
        source.rights_cleared_at = "2026-11-27T08:00:00Z";
        source.rights_clearance_reference = body.review_reference;
        return route.fulfill({ json: computeDetail() });
      }
      if (p === "/api/v1/admin/knowledge/sources/fictional-jyotish/2/chunks") {
        const activeApp = approvals.find((a) => a.status === "active") ?? null;
        return route.fulfill({
          json: {
            items: [
              {
                ...chunk,
                has_active_display_approval: Boolean(activeApp),
                display_approval_status: activeApp ? "active" : approvals[0]?.status ?? null,
                retrieval_eligible: Boolean(source.enabled && activeApp),
                explanation_status: explanationStatus(activeApp),
              },
            ],
            total: 1,
            limit,
            offset,
          },
        });
      }
      if (p === "/api/v1/admin/knowledge/sources/fictional-jyotish/2/chunks/moon-fifth") {
        const activeApp = approvals.find((a) => a.status === "active") ?? null;
        return route.fulfill({
          json: {
            ...chunk,
            active_display_approval: activeApp,
            retrieval_eligible: Boolean(source.enabled && activeApp),
            explanation_status: explanationStatus(activeApp),
          },
        });
      }
      if (p.endsWith("/editorial/approve")) {
        const body = JSON.parse(request.postData());
        assert.equal(body.expected_content_sha256, shaB);
        chunk.editorial_status = "approved";
        chunk.editorial_review = body.review_reference;
        chunk.editorial_reviewed_by = admin1.id;
        chunk.editorial_reviewed_at = "2026-11-27T08:05:00Z";
        return route.fulfill({
          json: {
            ...chunk,
            active_display_approval: null,
            retrieval_eligible: false,
            explanation_status: "ineligible",
          },
        });
      }
      if (p.endsWith("/display/approve")) {
        const body = JSON.parse(request.postData());
        assert.equal(body.citation_id, citation);
        assert.equal(body.expected_content_sha256, shaB);
        assert.equal(body.expected_language, "en");
        assert.equal(body.expected_source_version, 2);
        const appRecord = {
          id: uid(55 + approvals.length),
          citation_id: citation,
          source_id: source.source_id,
          source_version: 2,
          content_sha256: shaB,
          language: "en",
          status: "active",
          approved_by: admin1.id,
          approved_at: "2026-11-27T08:10:00Z",
          review_reference: body.review_reference,
          explanation_review_reference: null,
          revoked_by: null,
          revoked_at: null,
          revocation_reason: null,
        };
        approvals.unshift(appRecord);
        return route.fulfill({ status: 201, json: appRecord });
      }
      if (p.endsWith("/explanation/review")) {
        const body = JSON.parse(request.postData());
        const activeApp = approvals.find((a) => a.status === "active");
        assert.equal(body.citation_id, citation);
        assert.equal(body.expected_content_sha256, shaB);
        assert.equal(body.expected_language, "en");
        assert.equal(body.expected_source_version, 2);
        assert.deepEqual(body.expected_applicability, chunk.applicability);
        assert.equal(body.expected_approval_id, activeApp.id);
        assert.equal(body.confirmed, true);

        const replacement = {
          ...activeApp,
          id: uid(55 + approvals.length),
          approved_at: "2026-11-27T08:17:00Z",
        };
        activeApp.status = "superseded";
        activeApp.revoked_by = admin1.id;
        activeApp.revoked_at = replacement.approved_at;
        approvals.unshift(replacement);
        if (replaceBeforeExplanationReview) {
          replaceBeforeExplanationReview = false;
          activeApp.revocation_reason = "A different administrator replaced the inspected approval";
          return route.fulfill({ status: 409, json: { detail: { code: "conflict" } } });
        }
        assert.equal(body.decision, activeApp.explanation_review_reference ? "remove" : "attest");
        replacement.review_reference = body.review_reference;
        replacement.explanation_review_reference =
          body.decision === "attest" ? body.review_reference : null;
        activeApp.revocation_reason = body.decision === "attest"
          ? "Replaced by explanation attestation" : "Explanation eligibility removed";
        return route.fulfill({ json: replacement });
      }
      if (p.endsWith("/display/revoke")) {
        const body = JSON.parse(request.postData());
        const activeApp = approvals.find((a) => a.status === "active");
        activeApp.status = "revoked";
        activeApp.revoked_by = admin1.id;
        activeApp.revoked_at = "2026-11-27T08:12:00Z";
        activeApp.revocation_reason = body.reason;
        return route.fulfill({ json: activeApp });
      }
      if (p.endsWith("/publish")) {
        const body = JSON.parse(request.postData());
        source.enabled = true;
        predecessorEnabled = false;
        source.publication_review = body.publication_review;
        source.published_by = admin1.id;
        source.published_at = "2026-11-27T08:15:00Z";
        return route.fulfill({ json: computeDetail() });
      }
      if (p.endsWith("/withdraw")) {
        const body = JSON.parse(request.postData());
        const isRights = Boolean(body.rights_withdrawn);
        source.enabled = false;
        source.withdrawn_by = admin1.id;
        source.withdrawn_at = isRights ? "2026-11-27T08:25:00Z" : "2026-11-27T08:20:00Z";
        source.withdrawal_reason = body.reason;
        if (isRights) {
          source.rights_clearance_status = "withdrawn";
          source.rights_status = "excluded";
        }
        let revokedCount = 0;
        for (const item of approvals) {
          if (item.status === "active") {
            item.status = "revoked";
            item.revoked_by = admin1.id;
            item.revoked_at = source.withdrawn_at;
            item.revocation_reason = `Source withdrawn: ${body.reason}`;
            revokedCount += 1;
          }
        }
        return route.fulfill({
          json: {
            source_id: source.source_id,
            version: source.version,
            rights_withdrawn: isRights,
            revoked_approval_count: revokedCount,
            purged_review_count: isRights ? 1 : 0,
            review_evidence_erased: isRights,
            source: computeDetail(),
          },
        });
      }
      if (p.endsWith("/approvals")) {
        return route.fulfill({ json: { items: approvals, total: approvals.length, limit, offset } });
      }
      return route.fulfill({ json: { items: [], total: 0, limit, offset } });
    },
  };
}

async function checkResponsiveAndCapture(page, name, headingText) {
  // WebKit on Windows can interpret the requested viewport in display-scaled pixels.
  const scale = page.viewportSize().width / await page.evaluate(() => innerWidth);
  const resize = (width, height) => page.setViewportSize({
    width: Math.round(width * scale),
    height: Math.round(height * scale),
  });
  for (const [locale, langBtn] of [["en", "EN"], ["ne", "नेपाली"]]) {
    await button(page, langBtn).click();
    if (locale === "en" && headingText.en) {
      await page.getByText(headingText.en).first().waitFor();
    }
    if (locale === "ne" && headingText.ne) {
      await page.getByText(headingText.ne).first().waitFor();
    }
    for (const width of [1440, 1280, 820, 768, 390, 375, 320]) {
      await resize(width, width < 768 ? 812 : 900);
      await page.evaluate(() => document.fonts.ready);
      const viewport = await page.evaluate(() => ({
        layoutWidth: innerWidth,
        visibleWidth: visualViewport?.width ?? innerWidth,
        scrollWidth: document.documentElement.scrollWidth,
      }));
      assert.ok(Math.abs(viewport.layoutWidth - width) <= 1, `Expected a ${width}px CSS viewport`);
      assert.ok(
        viewport.scrollWidth <= Math.ceil(viewport.visibleWidth),
        `${name} (${locale}) overflowed at ${width}px`,
      );
      if (width === 320 && [
        "knowledge-library", "knowledge-passage", "knowledge-published", "knowledge-explanation-reviewed",
      ].includes(name)) {
        if (!await page.evaluate(() => Boolean(window.axe))) await page.addScriptTag({ path: axePath });
        const violations = await page.evaluate(async () => (await window.axe.run({ runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] })).violations.map(rule => ({ id: rule.id, nodes: rule.nodes.map(node => node.target) })));
        assert.deepEqual(violations, [], name + " " + locale + " axe violations");
      }
      if (screenshots && [1440, 390].includes(width)) {
        await page.screenshot({
          path: path.join(screenshots, `${name}-${locale}-${width}.png`),
          fullPage: true,
        });
      }
    }
  }
  await button(page, "EN").click();
  await resize(1440, 900);
}

const context = await browser.newContext({
  viewport: { width: 1440, height: 900 },
  reducedMotion: "reduce",
});

try {
  const state = makeState();
  state.setUnavailable(true);

  await mockAcceptanceSignIn(context, admin1);

  await context.route("http://localhost:8000/api/v1/admin/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.pathname.startsWith("/api/v1/admin/knowledge")) {
      return state.handle(route, url, request);
    }
    const items = url.pathname === "/api/v1/admin/users" ? [admin1] : url.pathname === "/api/v1/admin/astrologers" ? [{
      user_id: uid(66), display_name: "Synthetic Practitioner Application", tradition: "Jyotish", status: "pending", approved_at: null,
    }] : [];
    return route.fulfill({ json: { items, total: items.length, limit: Number(url.searchParams.get("limit") ?? 20), offset: 0 } });
  });

  const page = await context.newPage();
  const pageErrors = [];
  page.on("pageerror", (err) => pageErrors.push(err.message));

  await signInWithAcceptanceFixture(page, origin, "/admin", admin1);
  await button(page, "User management").click();
  await page.getByRole("row").filter({ hasText: admin1.email }).waitFor();
  await page.getByText("Your account", { exact: true }).waitFor();
  await button(page, "Astrologer approvals").click();
  await page.getByRole("row").filter({ hasText: "Synthetic Practitioner Application" }).getByRole("button", { name: "Approve", exact: true }).waitFor();
  await button(page, "Review oversight").click();
  await page.getByRole("heading", { name: "Review oversight", exact: true }).waitFor();
  await button(page, "Knowledge library").waitFor();

  // 1. Unavailable editorial 503 state
  await button(page, "Knowledge library").click();
  await page.getByRole("heading", { name: "Editorial administration unavailable" }).waitFor();
  await checkResponsiveAndCapture(page, "knowledge-unavailable", {
    en: "Editorial administration unavailable",
    ne: "सम्पादकीय प्रशासन उपलब्ध छैन",
  });

  // 2. Empty library state + 2-step draft manifest import
  state.setUnavailable(false);
  await button(page, "Refresh").click();
  await page.getByText("No knowledge source releases have been imported into this environment.").waitFor();
  await button(page, "Import draft manifest").click();
  await page.getByLabel("Or paste manifest JSON").fill('{"draft": true}');
  await button(page, "Validate manifest").click();
  await page.getByRole("heading", { name: "Validation preview" }).waitFor();
  await button(page, "Confirm draft import").click();
  await page.getByRole("heading", { name: "Fictional Classical Jyotish" }).waitFor();

  // 3. Stale digest error then successful human rights clearance
  await page.getByRole("checkbox", { name: /inspected the exact edition/i }).check();
  await page.getByLabel("Human clearance review reference").fill("CLEARANCE-2026-01");
  await button(page, "Record human rights clearance").click();
  await page.getByText(/checksum changed before confirmation/i).waitFor();

  await page.getByRole("checkbox", { name: /inspected the exact edition/i }).check();
  await page.getByLabel("Human clearance review reference").fill("CLEARANCE-2026-01");
  await button(page, "Record human rights clearance").click();
  await page.getByText("Cleared by human review").first().waitFor();

  // 4. Passage inspection -> editorial approval -> exact-text display approval
  const passages = button(page, "Passages");
  await passages.press("Enter");
  assert.equal(await passages.getAttribute("aria-pressed"), "true");
  await page.getByRole("button", { name: /moon-fifth/i }).click();
  await page.getByRole("region", { name: "Passage assessment", exact: true }).and(page.locator(":focus")).waitFor();
  await page.locator("blockquote").filter({ hasText: "Fictional synthetic verse regarding Chandra in the fifth bhava for reflection." }).waitFor();

  // Bulk approve must NOT exist anywhere
  assert.equal(await page.getByRole("button", { name: /approve all|bulk/i }).count(), 0);

  await page.getByRole("checkbox", { name: /read the verbatim passage/i }).check();
  await page.getByLabel("Editorial review reference").fill("ED-NOTE-2026-01");
  await button(page, "Approve passage editorially").click();

  // Compact editorial approval record hides reassessment form until explicitly requested
  await page.getByText("Editorial approval recorded").waitFor();
  assert.equal(await page.getByLabel("Editorial review reference").count(), 0);
  await button(page, "Reassess editorial review").click();
  await page.getByLabel("Editorial review reference").waitFor();
  await button(page, "Cancel reassessment").click();
  assert.equal(await page.getByLabel("Editorial review reference").count(), 0);

  // image_sha256 lives inside expandable Technical digests, hidden by default
  assert.equal(await page.getByText("image_sha256").count(), 0);
  assert.equal(await page.getByText("Image SHA-256").isVisible(), false);
  await page.getByText("Technical digests and actor identifiers").click();
  await page.getByText("Image SHA-256").waitFor({ state: "visible" });
  await page.getByText("Technical digests and actor identifiers").click();

  await page.getByRole("checkbox", { name: /approve public display of this exact passage/i }).check();
  await page.getByLabel("Display approval reference").fill("DISP-SIGN-2026-01");
  await button(page, "Approve exact text for display").click();
  await page.getByText("Active display approval recorded").waitFor();

  // Verify Nepali metadata localisation preserves canonical citation ID and verbatim text
  await button(page, "नेपाली").click();
  await page.locator("dt").filter({ hasText: /^अध्याय$/ }).waitFor({ state: "visible" });
  await page.locator("dt").filter({ hasText: /^पृष्ठ$/ }).waitFor({ state: "visible" });
  await page.locator("dt").filter({ hasText: /^श्लोक$/ }).waitFor({ state: "visible" });
  await page.locator("dt").filter({ hasText: /^ग्रह$/ }).waitFor({ state: "visible" });
  await page.locator("dt").filter({ hasText: /^भाव$/ }).waitFor({ state: "visible" });
  await page.locator("dd").filter({ hasText: /^चन्द्र$/ }).waitFor({ state: "visible" });
  await page.locator("dd").filter({ hasText: /^भावमा ग्रह$/ }).waitFor({ state: "visible" });
  await page.getByText("fictional-jyotish@2/moon-fifth@2").first().waitFor({ state: "visible" });
  await page
    .locator("blockquote")
    .filter({
      hasText: "Fictional synthetic verse regarding Chandra in the fifth bhava for reflection.",
    })
    .waitFor({ state: "visible" });
  await button(page, "EN").click();

  await checkResponsiveAndCapture(page, "knowledge-passage", {
    en: "Passage assessment",
    ne: "अंश मूल्याङ्कन",
  });

  // 5. Publish with readiness count + supersession warning visible
  await button(page, "Publish & withdraw").click();
  await page.getByText(/1 passage\(s\) will be genuinely retrieval-eligible/i).waitFor();
  await page.getByText(/will atomically disable active release v1/i).waitFor();
  await page.getByLabel("Publication sign-off note").fill("PUB-SIGNOFF-V2");
  await page.getByRole("checkbox", { name: /confirm all rights, editorial, and display/i }).check();
  await button(page, "Publish release").click();
  await button(page, "Confirm").click();
  await page.getByText("Serving (1 usable)").first().waitFor();
  await page.getByText("Release is currently published").waitFor();
  assert.equal(await page.getByText(/will atomically disable active release/i).count(), 0);

  await checkResponsiveAndCapture(page, "knowledge-published", {
    en: "Release is currently published",
    ne: "यो संस्करण हाल प्रकाशित छ",
  });

  // 6. Inspect, attest and remove explanation eligibility with live conflict refresh.
  await passages.click();
  await page.getByRole("button", { name: /moon-fifth/i }).click();
  const inspector = page.getByRole("region", { name: "Passage assessment", exact: true });
  const attest = button(page, "Record explanation attestation");
  const reference = page.getByLabel("Explanation review reference");
  const confirmExplanation = page.getByRole("checkbox", { name: /adequately explains/i });
  await inspector.getByText("Explanation review pending", { exact: true }).waitFor();
  assert.equal(await attest.isDisabled(), true);
  await reference.fill("EXPLAIN-STALE");
  assert.equal(await attest.isDisabled(), true);
  await confirmExplanation.check();
  await attest.click();
  await page.getByText(/conflicts with the release's current publication/).waitFor();
  await inspector.getByText(uid(56), { exact: true }).waitFor();
  assert.equal(await confirmExplanation.isChecked(), false);
  assert.equal(await reference.inputValue(), "");
  await confirmExplanation.check();
  await reference.fill("EXPLAIN-SYNTHETIC");
  await attest.click();
  await inspector.getByText("Explanation reviewed", { exact: true }).waitFor();
  await checkResponsiveAndCapture(page, "knowledge-explanation-reviewed", {
    en: "Assistant explanation review",
    ne: "सहायकको व्याख्याका लागि समीक्षा",
  });
  await button(page, "EN").click();
  const remove = button(page, "Remove explanation eligibility");
  assert.equal(await remove.isDisabled(), true);
  await page.getByRole("checkbox", { name: /should stop serving/i }).check();
  await reference.fill("REMOVE-SYNTHETIC");
  await remove.click();
  await inspector.getByText("Explanation review pending", { exact: true }).waitFor();
  await inspector.getByText("Active display approval recorded", { exact: true }).waitFor();
  await button(page, "Approval history").click();
  await page.getByText("EXPLAIN-SYNTHETIC", { exact: true }).waitFor();
  await page.getByText("Explanation attestation", { exact: true }).waitFor();
  await page.getByText("REMOVE-SYNTHETIC", { exact: true }).waitFor();
  await passages.click();
  await page.getByRole("button", { name: /moon-fifth/i }).click();

  // Revoke display approval -> release remains Enabled · 0 usable passages.
  await button(page, "Revoke display approval").click();
  await page.getByLabel("Reason").fill("Needs fresh verification");
  await button(page, "Confirm").click();
  await page.getByText("Enabled · 0 usable passages").first().waitFor();
  await page.getByText(/zero passages currently hold an active exact-text display approval/i).waitFor();

  // 7. Re-approve display -> verify Approval history -> ordinary Editorial Withdrawal
  await page.getByRole("checkbox", { name: /approve public display of this exact passage/i }).check();
  await page.getByLabel("Display approval reference").fill("DISP-SIGN-2026-02");
  await button(page, "Approve exact text for display").click();

  await button(page, "Approval history").click();
  await page.getByText("DISP-SIGN-2026-02").waitFor();
  await page.getByText("Needs fresh verification").waitFor();

  await button(page, "Publish & withdraw").click();
  await page.getByLabel("Withdrawal reason").fill("Editorial revision needed");
  await button(page, "Withdraw release").click();
  await button(page, "Confirm").click();
  await page.getByText(/Release withdrawn\. Revoked approvals: 1\. Purged\/redacted reviews: 0\./).waitFor();
  await page.getByRole("heading", { name: "Editorially withdrawn release" }).waitFor();
  await page.getByText(/Withdrawn versions cannot be re-cleared, re-approved for display, or republished.*\(v3\)/i).waitFor();
  // Editorial withdrawal must NOT show publish controls, supersession warning, or redundant editorial radio
  assert.equal(await page.getByRole("button", { name: /Publish release/i }).count(), 0);
  assert.equal(await page.getByText(/Publication is disabled until/i).count(), 0);
  assert.equal(await page.getByText(/will atomically disable active release/i).count(), 0);
  assert.equal(await page.getByRole("radio", { name: /Editorial withdrawal/i }).count(), 0);
  await page.getByRole("heading", { name: "Escalate to permanent rights withdrawal" }).waitFor();

  // Verify Provenance & rights and Passages also lock editorial-withdrawn version accurately
  await button(page, "Provenance & rights").click();
  await page.getByText(/Rights clearance cannot be modified on a withdrawn version/i).waitFor();
  assert.equal(await page.getByRole("button", { name: /Record human rights clearance/i }).count(), 0);
  await passages.click();
  await page.getByRole("button", { name: /moon-fifth/i }).click();
  await page.getByText(/Editorial and display approval actions are closed for this version/i).waitFor();
  assert.equal(await page.getByRole("button", { name: /Approve exact text for display/i }).count(), 0);
  await button(page, "Publish & withdraw").click();

  await checkResponsiveAndCapture(page, "knowledge-editorial-withdrawn", {
    en: "Editorially withdrawn release",
    ne: "सम्पादकीय रूपमा फिर्ता लिइएको संस्करण",
  });

  // 8. Escalate from editorial withdrawal -> permanent Rights Withdrawal (terminal state)
  await page.getByText(/Mandatory consequences of rights withdrawal/i).waitFor();
  await page.getByText(/HTTP chat responses already delivered to clients/i).waitFor();
  await page.getByRole("checkbox", { name: /irreversible rights-withdrawal consequences/i }).check();
  await page.getByLabel("Withdrawal reason").fill("Third-party rights notice");
  await button(page, "Escalate to rights withdrawal").click();
  await button(page, "Confirm").click();
  await page.getByText(/Release withdrawn\. Revoked approvals: 0\. Purged\/redacted reviews: 1\./).waitFor();

  // Terminal rights-withdrawn checks: no publish controls, no supersession warning, no withdrawal controls
  await page.getByRole("heading", { name: "Permanently rights-withdrawn release" }).waitFor();
  await page.getByText(/Permanently rights-excluded releases cannot be/i).waitFor();
  assert.equal(await page.getByText(/will atomically disable active release/i).count(), 0);
  assert.equal(await page.getByText(/Publication is disabled until/i).count(), 0);
  assert.equal(await page.getByRole("button", { name: /Publish release/i }).count(), 0);
  assert.equal(await page.getByRole("button", { name: /Withdraw release|Escalate to rights withdrawal/i }).count(), 0);

  await checkResponsiveAndCapture(page, "knowledge-rights-withdrawn", {
    en: "Permanently rights-withdrawn release",
    ne: "अधिकार स्थायी रूपमा फिर्ता लिइएको संस्करण",
  });

  // 9. Superseded release (v1): no publish controls or supersession warning; rights-withdrawal only
  await button(page, "← Back to knowledge library").click();
  await page.getByRole("button", { name: "Inspect release" }).nth(1).waitFor();
  await checkResponsiveAndCapture(page, "knowledge-library", {
    en: "Fictional Classical Jyotish",
    ne: "Fictional Classical Jyotish",
  });
  await page.getByRole("button", { name: "Inspect release" }).nth(1).click();
  await button(page, "Publish & withdraw").click();
  await page.getByRole("heading", { name: "Superseded release" }).waitFor();
  assert.equal(await page.getByRole("button", { name: /Publish release/i }).count(), 0);
  assert.equal(await page.getByRole("radio", { name: /Editorial withdrawal/i }).count(), 0);
  await page.getByRole("heading", { name: "Escalate to permanent rights withdrawal" }).waitFor();

  // 10. 401 / session loss immediately clears knowledge state and prevents stale data exposure
  state.setForceExpired(true);
  await button(page, "Refresh").click();
  await page.getByText("Your session has expired. Sign in again to continue.").waitFor();
  assert.equal(await page.getByRole("heading", { name: "Fictional Classical Jyotish" }).count(), 0);

  // Zero browser storage leakage
  assert.deepEqual(await page.evaluate(() => Object.keys(localStorage)), []);
  assert.deepEqual(await page.evaluate(() => Object.keys(sessionStorage)), []);
  assert.deepEqual(pageErrors, []);
  console.log("Admin Knowledge Playwright checks passed across EN/NE and desktop/tablet/mobile.");
} finally {
  await context.close();
  await browser.close();
}
