import assert from "node:assert/strict";
import { copyFile, mkdir, mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { createRequire } from "node:module";
import path from "node:path";
import { test } from "node:test";
import { chromium } from "playwright";
import { acceptanceDasha, acceptancePositions, mintSession, mockAcceptanceSignIn, signInWithAcceptanceFixture } from "./acceptance-fixtures.mjs";
import { SAMPLE_NORTH_LONDON_CHART_FACTS } from "../src/lib/kundali/sample-north-london.ts";

const origin = process.env.KUNDALI_REVIEWS_ORIGIN ?? "http://127.0.0.1:3102";
const screenshotDir = process.env.KUNDALI_REVIEWS_SCREENSHOTS ?? "D:\\DevCache\\kundali-review-e2e-shots";
await mkdir(screenshotDir, { recursive: true });
const recordingDir = process.env.KUNDALI_REVIEWS_RECORDING;
if (recordingDir) await mkdir(recordingDir, { recursive: true });
const axePath = createRequire(import.meta.url).resolve("axe-core/axe.min.js");

const UID_OWNER = "11111111-1111-4111-8111-111111111101";
const UID_OWNER_B = "11111111-1111-4111-8111-111111111102";
const UID_ASTRO = "22222222-2222-4222-8222-222222222201";
const UID_ADMIN = "33333333-3333-4333-8333-333333333301";
const PROFILE_ID = "44444444-4444-4444-8444-444444444401";
const SNAP_ID = "55555555-5555-4555-8555-555555555501";
const REV_1 = "66666666-6666-4666-8666-666666666601";
const REV_2 = "66666666-6666-4666-8666-666666666602";
const REV_3 = "66666666-6666-4666-8666-666666666603";
const DEC_1 = "77777777-7777-4777-8777-777777777701";
const SHA_1 = "a".repeat(64);
const SHA_2 = "b".repeat(64);
const CSHA = "c".repeat(64);
const NOW = "2026-12-01T10:00:00Z";

const OWNER_PII = "private-owner-secret@example.com";

async function checkResponsiveAndLocale(page, name, headingByLocale) {
  for (const [locale, langBtn] of [["en", "EN"], ["ne", "नेपाली"]]) {
    await page.getByRole("button", { name: langBtn, exact: true }).click();
    await page.getByRole("heading", { name: headingByLocale[locale] }).first().waitFor();
    for (const width of [1440, 1280, 820, 768, 390, 375, 320]) {
      await page.setViewportSize({ width, height: width < 768 ? 812 : 900 });
      await page.evaluate(() => document.fonts.ready);
      const noOverflow = await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);
      assert.ok(noOverflow, `${name} (${locale}) overflowed horizontally at ${width}px`);
      if (width === 320 && name !== "user-reviews") {
        if (!await page.evaluate(() => Boolean(window.axe))) await page.addScriptTag({ path: axePath });
        const violations = await page.evaluate(async () => (await window.axe.run({ runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] })).violations.map(rule => rule.id));
        assert.deepEqual(violations, [], `${name} ${locale} axe violations`);
      }
      if (process.env.KUNDALI_ACCEPTANCE_CONCISE !== "1" && [1440, 390].includes(width)) {
        await page.screenshot({
          path: path.join(screenshotDir, `${name}-${locale}-${width}.png`),
          fullPage: true,
        });
      }
    }
  }
  await page.getByRole("button", { name: "EN", exact: true }).click();
  await page.setViewportSize({ width: 1440, height: 900 });
}

function attachErrorGuards(page) {
  const errors = [];
  page.on("pageerror", (err) => errors.push(`pageerror: ${err.message}`));
  page.on("console", (msg) => {
    if (msg.type() === "error" && !msg.text().includes("status of 4")) {
      errors.push(`console.error: ${msg.text()}`);
    }
  });
  page.on("requestfailed", (req) => {
    const errText = req.failure()?.errorText ?? "";
    if (errText !== "net::ERR_ABORTED") errors.push(`requestfailed: ${req.url()} (${errText})`);
  });
  return errors;
}

function makeEvidence(passageText = "Synthetic offline test fixture text for house five Moon placement.") {
  return {
    schema_version: 1,
    scope: "chart",
    language: "en",
    conventions: {
      engine_version: "0.2.0",
      ayanamsha: "lahiri",
      house_system: "whole_sign",
      node_type: "mean",
      year_days: 365.25,
      ephemeris_source: "swieph",
      time_certainty: "exact",
      lagna_boundary_sensitive: false,
    },
    facts: [
      {
        kind: "placement",
        fact_id: "f_moon",
        planet: "Moon",
        sign: "Cancer",
        house: 5,
        nakshatra: "Pushya",
        pada: 2,
        retrograde: false,
        certainty: "exact",
      },
    ],
    sources: [
      {
        citation_id: "synthetic-fixture@1/moon-house-5@1",
        source_version: 1,
        language: "en",
        tier: 1,
        title: "Synthetic Test Treatise (Fictional Fixture)",
        author: "Synthetic Test Author",
        edition: null,
        chapter: "24",
        page: null,
        verse: "5",
        attribution: "Fictional Offline Test Fixture — Not an Approved Classical Source",
        passage_text: passageText,
        content_sha256: CSHA,
      },
    ],
    claim: {
      kind: "interpretation",
      target: { topic: "planet_in_house", planet: "Moon", house: 5 },
      claim_text: "Moon is in house 5 (Cancer).",
      rendered_answer: "Moon is in house 5 (Cancer).",
      disclaimer: "Astronomy determines positions; traditional meanings are for reflection.",
      conditional: false,
      citation_id: "synthetic-fixture@1/moon-house-5@1",
    },
  };
}

test("user acceptance from public sign-in through profile, chart, Dasha, review, transits and privacy", { timeout: 90_000 }, async () => {
  const browser = await chromium.launch();
  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, reducedMotion: "reduce" });
    const page = await context.newPage();
    const errors = attachErrorGuards(page);

    const owner = { id: UID_OWNER, email: OWNER_PII, role: "user", is_active: true, language: "en", created_at: NOW };
    const profile = {
      id: PROFILE_ID, owner_id: UID_OWNER, label: "Synthetic Review Subject",
      input_calendar: "AD", entered_date: "2015-05-15", date_ad: "2015-05-15",
      time_certainty: "exact", time_local: "14:30:00", latitude: 51.5074, longitude: -0.1278,
      place_name: "London (synthetic fixture)", timezone: "Europe/London", created_at: NOW, updated_at: NOW,
    };
    const postedReviews = [];
    let savedProfile = null;
    const ownerItems = [
      {
        review_id: REV_2,
        submission_reason: "user_requested",
        status: "correction_requested",
        language: "en",
        evidence_scope: "chart",
        snapshot_id: SNAP_ID,
        evidence_schema_version: 1,
        evidence_sha256: SHA_2,
        consent_granted_at: NOW,
        consent_withdrawn_at: null,
        evidence_purged_at: null,
        created_at: NOW,
        completed_at: NOW,
        cancelled_at: null,
        decision: {
          decision: "correction_requested",
          reason_code: "conditional_framing_needed",
          reviewer_display_name: "Acharya Dev",
          reviewer_note: "SENTINEL_PRACTITIONER_NOTE",
          proposed_text: "SENTINEL_PROPOSED_TEXT",
          decided_at: NOW,
          notes_redacted_at: null,
        },
      },
    ];

    await mockAcceptanceSignIn(context, owner);
    await context.route("http://localhost:8000/api/v1/**", async (route) => {
      const req = route.request();
      const url = new URL(req.url());
      if (url.pathname === "/api/v1/profiles") {
        if (req.method() === "POST") {
          assert.deepEqual(req.postDataJSON(), {
            label: profile.label, input_calendar: "AD", entered_date: profile.entered_date, time_certainty: "exact",
            time_local: "14:30", place_name: profile.place_name, latitude: profile.latitude, longitude: profile.longitude, timezone: profile.timezone,
          });
          savedProfile = profile;
          return route.fulfill({ status: 201, json: savedProfile });
        }
        return route.fulfill({ json: { items: savedProfile ? [savedProfile] : [], total: Number(Boolean(savedProfile)), limit: 50, offset: 0 } });
      }
      if (url.pathname === `/api/v1/charts/${SNAP_ID}/dasha`) {
        return route.fulfill({ json: acceptanceDasha(SNAP_ID, "c_rev", url.searchParams.get("as_of")) });
      }
      if (url.pathname === "/api/v1/transits/positions") {
        return route.fulfill({ json: acceptancePositions(NOW) });
      }
      if (url.pathname === `/api/v1/profiles/${PROFILE_ID}/chart`) {
        return route.fulfill({
          headers: { Location: `/api/v1/charts/${SNAP_ID}`, "Access-Control-Expose-Headers": "Location" },
          json: {
            profile_id: PROFILE_ID, profile_updated_at: NOW, input_calendar: "AD", time_certainty: "exact",
            chart: {
              ...SAMPLE_NORTH_LONDON_CHART_FACTS, chart_id: "c_rev",
            },
          },
        });
      }
      if (url.pathname === "/api/v1/chat") {
        const body = req.postDataJSON();
        if (body.question.includes("abstention")) {
          return route.fulfill({
            json: {
              language: body.language,
              outcome: "insufficient_knowledge",
              answer: "No approved source is available for this question.",
              claims: [],
              citations: [],
              disclaimer: "Traditional framing.",
              snapshot: { snapshot_id: SNAP_ID, is_current_profile_revision: true, time_certainty: "exact" },
              evaluated_at: null,
              reviewable_claim: null,
            },
          });
        }
        return route.fulfill({
          json: {
            language: body.language,
            outcome: "answered",
            answer: "Your Moon is in house 8.",
            claims: [{ kind: "chart_fact", target: { topic: "planet_in_house", planet: "Moon", house: 8 }, text: "Your Moon is in house 8.", conditional: false, citation_id: null }],
            citations: [],
            disclaimer: "Traditional framing.",
            snapshot: { snapshot_id: SNAP_ID, is_current_profile_revision: true, time_certainty: "exact" },
            evaluated_at: null,
            reviewable_claim: { kind: "chart_fact", fact_id: "f_moon", target: { topic: "planet_in_house", planet: "Moon", house: 8 }, certainty: "exact" },
          },
        });
      }
      if (url.pathname === "/api/v1/reviews" && req.method() === "POST") {
        const body = req.postDataJSON();
        postedReviews.push(body);
        const created = {
          review_id: REV_1,
          submission_reason: body.submission_reason,
          status: "submitted",
          language: body.language,
          evidence_scope: "chart",
          snapshot_id: body.snapshot_id,
          evidence_schema_version: 1,
          evidence_sha256: SHA_1,
          consent_granted_at: NOW,
          consent_withdrawn_at: null,
          evidence_purged_at: null,
          created_at: NOW,
          completed_at: null,
          cancelled_at: null,
          decision: null,
        };
        ownerItems.unshift(created);
        return route.fulfill({ status: 201, json: created });
      }
      if (url.pathname === "/api/v1/reviews" && req.method() === "GET") {
        return route.fulfill({ json: { items: ownerItems, total: ownerItems.length, limit: 20, offset: 0 } });
      }
      if (url.pathname === `/api/v1/reviews/${REV_2}` && req.method() === "GET") {
        return route.fulfill({ json: ownerItems.find((i) => i.review_id === REV_2) });
      }
      if (url.pathname === `/api/v1/reviews/${REV_1}/cancel`) {
        const target = ownerItems.find((i) => i.review_id === REV_1);
        target.status = "cancelled";
        target.snapshot_id = null;
        target.evidence_purged_at = NOW;
        target.cancelled_at = NOW;
        return route.fulfill({ json: target });
      }
      const withdrawMatch = url.pathname.match(/^\/api\/v1\/reviews\/([^/]+)\/withdraw-consent$/);
      if (withdrawMatch) {
        const target = ownerItems.find((i) => i.review_id === withdrawMatch[1]);
        target.snapshot_id = null;
        target.consent_withdrawn_at = NOW;
        target.evidence_purged_at = NOW;
        if (target.decision) {
          target.decision.reviewer_note = null;
          target.decision.proposed_text = null;
          target.decision.notes_redacted_at = NOW;
        }
        return route.fulfill({ json: target });
      }
      throw new Error(`Unhandled user route ${req.method()} ${url.pathname}`);
    });

    await signInWithAcceptanceFixture(page, origin, "/user", owner, true);
    await page.getByRole("button", { name: "New Profile", exact: true }).click();
    await page.getByRole("button", { name: "AD", exact: true }).click();
    await page.getByRole("button", { name: "Enter location manually" }).click();
    for (const [field, value] of Object.entries({ label: profile.label, date: profile.entered_date, time: "14:30",
      place: profile.place_name, tz: profile.timezone, lat: String(profile.latitude), lon: String(profile.longitude) })) {
      await page.locator(`#bp-${field}`).fill(value);
    }
    await page.getByRole("button", { name: "Save Profile", exact: true }).click();
    await page.getByText("Saved new encrypted birth profile.", { exact: true }).waitFor();
    await page.getByRole("button", { name: "My Kundali", exact: true }).click();
    await page.getByRole("button", { name: "Calculate Chart", exact: true }).click();
    await page.getByRole("region", { name: "Vimshottari Dasha", exact: true }).getByRole("group", { name: /mahadasha/i }).waitFor();
    await page.locator("main").getByRole("link", { name: "Grounded Assistant", exact: true }).click();
    await page.waitForURL(`${origin}/user/assistant`);

    // 1. Answered claim has Request review; abstention has none.
    await page.getByLabel("Your question").fill("Which house is my Moon in?");
    await page.getByRole("button", { name: "Send question", exact: true }).click();
    await page.getByText("Your Moon is in house 8.").waitFor();
    assert.equal(await page.getByRole("button", { name: "Request review", exact: true }).count(), 1);

    await page.getByLabel("Your question").fill("Trigger abstention");
    await page.getByRole("button", { name: "Send question", exact: true }).click();
    await page.getByText("No approved source is available for this question.").waitFor();
    assert.equal(await page.getByRole("button", { name: "Request review", exact: true }).count(), 1);

    // 2. Open review request -> verify unchecked consent, natural user-facing copy, and submit.
    const reviewTrigger = page.getByRole("button", { name: "Request review", exact: true });
    await reviewTrigger.press("Enter");
    const reviewForm = page.getByRole("group", { name: "Submit reading for astrologer review" });
    await reviewForm.waitFor();
    assert.equal(await reviewForm.getByRole("heading").evaluate(heading => heading === document.activeElement), true);
    await reviewForm.getByRole("button", { name: "Close review request", exact: true }).press("Enter");
    assert.equal(await reviewTrigger.evaluate(button => button === document.activeElement), true);
    await reviewTrigger.press("Enter");
    await page.getByText("What is shared with a reviewer").waitFor();
    assert.equal(await page.getByText(/Unchecked by default/i).count(), 0);
    const consentBox = page.getByRole("checkbox");
    assert.equal(await consentBox.isChecked(), false);
    const submitBtn = page.getByRole("button", { name: "Submit for review", exact: true });
    assert.equal(await submitBtn.isDisabled(), true);
    await reviewForm.screenshot({ path: path.join(screenshotDir, "assistant-consent-unchecked-en.png") });

    await page.getByLabel("Why are you requesting a review?").selectOption("user_flagged");
    await consentBox.check();
    assert.equal(await submitBtn.isDisabled(), false);
    await page.screenshot({ path: path.join(screenshotDir, "user-assistant-submit-en-1440.png"), fullPage: true });

    await submitBtn.click();
    await page.getByText(/Review request submitted/).waitFor();
    assert.equal(postedReviews.length, 1);
    assert.deepEqual(postedReviews[0], {
      consent_granted: true,
      submission_reason: "user_flagged",
      language: "en",
      snapshot_id: SNAP_ID,
      claim: { kind: "chart_fact", fact_id: "f_moon", target: { topic: "planet_in_house", planet: "Moon", house: 8 }, certainty: "exact" },
    });

    // 3. Navigate to /user/reviews, inspect decided feedback, cancel open, withdraw consent.
    await page.getByRole("link", { name: "View in My Reviews", exact: true }).click();
    await page.waitForURL(`${origin}/user/reviews`);
    await page.getByText("SENTINEL_PRACTITIONER_NOTE").waitFor({ state: "detached" });

    // Inspect decided item
    await page.getByRole("button", { name: "Details", exact: true }).nth(1).click();
    await page.getByText("SENTINEL_PRACTITIONER_NOTE").waitFor();
    await page.getByText("SENTINEL_PROPOSED_TEXT").waitFor();
    await checkResponsiveAndLocale(page, "user-reviews", { en: "My Reviews", ne: "मेरा समीक्षाहरू" });

    // Cancel open item -> Escape closes dialog, then Confirm executes cancel
    await page.getByRole("button", { name: "Cancel review", exact: true }).first().click();
    await page.getByText("Cancel this open review?").waitFor();
    await page.keyboard.press("Escape");
    assert.equal(await page.getByText("Cancel this open review?").count(), 0);
    await page.getByRole("button", { name: "Cancel review", exact: true }).first().click();
    await page.getByRole("button", { name: "Confirm", exact: true }).click();
    await page.getByText("Review cancelled and derived evidence purged.").waitFor();

    // Withdraw consent on completed item -> verify purge & redaction
    await page.getByRole("row").filter({ hasText: "Correction suggested" }).getByRole("button", { name: "Withdraw consent", exact: true }).click();
    await page.getByText("Withdraw review consent?").waitFor();
    await page.getByRole("button", { name: "Confirm", exact: true }).click();
    await page.getByText("Consent withdrawn, derived evidence purged, and feedback notes redacted.").waitFor();
    assert.equal(await page.getByText("SENTINEL_PRACTITIONER_NOTE").count(), 0);
    assert.equal(await page.getByText("SENTINEL_PROPOSED_TEXT").count(), 0);
    assert.ok(await page.getByText("Practitioner notes redacted after consent withdrawal").first().isVisible());

    await page.locator('nav a[href="/user/transits"]').click();
    await page.getByRole("table", { name: "Planetary positions" }).waitFor();
    assert.equal(await page.locator('nav a[href="/user/transits"]').getAttribute("aria-current"), "page");
    await page.locator("header summary").click();
    await page.locator('header a[href^="/privacy"]').click();
    await page.getByRole("button", { name: "Download JSON", exact: true }).waitFor();
    const erase = page.getByRole("button", { name: "Delete account…" });
    await erase.click();
    await page.getByRole("dialog", { name: "Permanently delete your account?" }).waitFor();
    await page.keyboard.press("Escape");
    await erase.and(page.locator(":focus")).waitFor();

    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
});

test("astrologer claim, evidence view, conflicts, decisions, and suspension 403 clearance", { timeout: 90_000 }, async () => {
  const profile = await mkdtemp(path.join(tmpdir(), "kundali-review-"));
  let context;
  let recordingPath;
  try {
    context = await chromium.launchPersistentContext(profile, { channel: "chromium", viewport: null, reducedMotion: recordingDir ? "no-preference" : "reduce",
      args: ["--window-size=660,900", "--force-device-scale-factor=1"],
      recordVideo: recordingDir ? { dir: recordingDir, size: { width: 960, height: 600 } } : undefined });
    const page = await context.newPage();
    recordingPath = await page.video()?.path();
    await page.setViewportSize({ width: 1440, height: 900 });
    const errors = attachErrorGuards(page);

    const astro = { id: UID_ASTRO, email: "astro@example.com", role: "astrologer", is_active: true, language: "en", created_at: NOW };
    const queue = [
      {
        review_id: REV_1,
        submission_reason: "user_requested",
        status: "submitted",
        language: "en",
        evidence_scope: "chart",
        evidence_schema_version: 1,
        evidence_sha256: SHA_1,
        is_assigned_to_viewer: false,
        assigned_at: null,
        completed_at: null,
        created_at: NOW,
      },
      {
        review_id: REV_3,
        submission_reason: "user_flagged",
        status: "verified",
        language: "en",
        evidence_scope: "chart",
        evidence_schema_version: 1,
        evidence_sha256: SHA_1,
        is_assigned_to_viewer: false,
        assigned_at: NOW,
        completed_at: NOW,
        created_at: NOW,
      },
    ];
    let currentDigest = SHA_1;
    let triggerStaleOnce = true;
    let decideMode = "normal";

    await mockAcceptanceSignIn(context, astro);
    await context.route("http://localhost:8000/api/v1/**", async (route) => {
      const req = route.request();
      const url = new URL(req.url());
      if (url.pathname === "/api/v1/review/queue") {
        const statuses = url.searchParams.getAll("status");
        const limit = Number(url.searchParams.get("limit") ?? "20");
        const offset = Number(url.searchParams.get("offset") ?? "0");
        const filtered = statuses.length ? queue.filter((i) => statuses.includes(i.status)) : queue.filter((i) => i.status === "submitted" || i.status === "assigned");
        return route.fulfill({ json: { items: filtered, total: filtered.length, limit, offset } });
      }
      if (url.pathname === `/api/v1/review/${REV_1}/claim`) {
        const item = queue[0];
        item.status = "assigned";
        item.is_assigned_to_viewer = true;
        item.assigned_at = NOW;
        return route.fulfill({
          json: {
            ...item,
            evidence_sha256: currentDigest,
            evidence_available: true,
            evidence: makeEvidence("SENSITIVE_EVIDENCE_PASSAGE_MARKER"),
            consent_withdrawn_at: null,
            evidence_purged_at: null,
            decision: null,
          },
        });
      }
      if (url.pathname === `/api/v1/review/${REV_1}/release`) {
        const item = queue[0];
        item.status = "submitted";
        item.is_assigned_to_viewer = false;
        item.assigned_at = null;
        return route.fulfill({ json: item });
      }
      if (url.pathname === `/api/v1/review/${REV_1}` && req.method() === "GET") {
        currentDigest = SHA_2;
        const item = queue[0];
        return route.fulfill({
          json: {
            ...item,
            evidence_sha256: currentDigest,
            evidence_available: true,
            evidence: makeEvidence("SENSITIVE_EVIDENCE_PASSAGE_MARKER"),
            consent_withdrawn_at: null,
            evidence_purged_at: null,
            decision: null,
          },
        });
      }
      if (url.pathname === `/api/v1/review/${REV_1}/decide`) {
        if (decideMode === "suspend") {
          return route.fulfill({ status: 403, json: { detail: "Astrologer approval required" } });
        }
        const body = req.postDataJSON();
        if (triggerStaleOnce) {
          triggerStaleOnce = false;
          return route.fulfill({
            status: 422,
            json: { detail: { code: "invalid_evidence", message: "expected_evidence_sha256 does not match" } },
          });
        }
        assert.equal(body.expected_evidence_sha256, currentDigest);
        if (decideMode === "conflict") {
          return route.fulfill({ status: 409, json: { detail: "Review item already has a recorded decision" } });
        }
        const item = queue[0];
        item.status = body.decision;
        item.completed_at = NOW;
        return route.fulfill({
          json: {
            ...item,
            evidence_sha256: currentDigest,
            evidence_available: true,
            evidence: makeEvidence("SENSITIVE_EVIDENCE_PASSAGE_MARKER"),
            consent_withdrawn_at: null,
            evidence_purged_at: null,
            decision: {
              decision_id: DEC_1,
              decision: body.decision,
              reason_code: body.reason_code,
              reviewer_note: body.reviewer_note,
              proposed_text: body.proposed_text,
              evidence_schema_version: 1,
              evidence_sha256: currentDigest,
              decided_at: NOW,
              notes_redacted_at: null,
              decided_by_viewer: true,
            },
          },
        });
      }
      throw new Error(`Unhandled astro route ${req.method()} ${url.pathname}`);
    });

    await signInWithAcceptanceFixture(page, origin, "/astrologer", astro);
    await page.getByRole("button", { name: "Claim", exact: true }).waitFor();
    await page.getByText(REV_1, { exact: true }).waitFor();
    await checkResponsiveAndLocale(page, "astrologer-queue", { en: "Review queue", ne: "समीक्षा सूची" });
    await page.getByRole("button", { name: "Claim", exact: true }).click();
    await page.getByText("SENSITIVE_EVIDENCE_PASSAGE_MARKER").waitFor();
    await page.getByText("Lahiri (Chitrapaksha)").waitFor();
    await page.getByText("Exact birth time").waitFor();
    assert.equal(await page.getByText(OWNER_PII).count(), 0);
    // Technical metadata stays collapsed by default and opens via accessible <details> summary.
    await page.getByText("Technical details & audit metadata").click();
    await page.getByText("f_moon").waitFor();
    await page.getByText("Technical details & audit metadata").click();
    await checkResponsiveAndLocale(page, "astrologer-evidence", { en: "Review queue", ne: "समीक्षा सूची" });

    const chrome = await context.newPage();
    await chrome.goto("chrome://settings/appearance");
    await chrome.waitForFunction(() => window.chrome?.settingsPrivate);
    const setZoom = (scale) => chrome.evaluate(value => new Promise(resolve => window.chrome.settingsPrivate.setDefaultZoom(value, resolve)), scale);
    const savedDigest = currentDigest;
    const zoomPage = await context.newPage();
    const cdp = await context.newCDPSession(zoomPage);
    try {
      const { windowId } = await cdp.send("Browser.getWindowForTarget");
      await cdp.send("Browser.setWindowBounds", { windowId, bounds: { width: 660, height: 900 } });
      await setZoom(2);
      await zoomPage.goto(`${origin}/astrologer`);
      await zoomPage.waitForFunction(() => devicePixelRatio === 2 && innerWidth < 400);
      await zoomPage.getByRole("button", { name: "Assigned to me", exact: true }).click();
      await zoomPage.getByRole("button", { name: "Inspect", exact: true }).click();
      const decisionLink = zoomPage.getByRole("link", { name: "Record verification decision", exact: true });
      await decisionLink.press("Enter");
      const decisionHeading = zoomPage.locator("#practitioner-decision");
      assert.equal(await decisionHeading.evaluate(node => node === document.activeElement), true);
      await zoomPage.getByRole("region", { name: "Record verification decision" }).getByText(REV_1, { exact: true }).waitFor();
      assert.equal(await zoomPage.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
      const shot = await cdp.send("Page.captureScreenshot", { format: "png", captureBeyondViewport: false });
      await writeFile(path.join(screenshotDir, "astrologer-decision-en-200.png"), Buffer.from(shot.data, "base64"));
      await zoomPage.getByRole("link", { name: "Submitted claim & server answer" }).press("Enter");
      assert.equal(await zoomPage.locator("#practitioner-evidence").evaluate(node => node === document.activeElement), true);
      assert.equal(await zoomPage.getByText("SENSITIVE_EVIDENCE_PASSAGE_MARKER", { exact: true }).count(), 1);
    } finally {
      currentDigest = savedDigest;
      await setZoom(1);
      await cdp.detach();
      await zoomPage.close();
      await chrome.close();
      await page.setViewportSize({ width: 1440, height: 900 });
    }

    // Confirm Nepali certainty label and localized Nepali date render in Nepali mode.
    await page.getByRole("button", { name: "नेपाली", exact: true }).click();
    await page.getByText("सटीक जन्म समय").waitFor();
    await page.getByText("प्राविधिक विवरण र अडिट मेटाडेटा").click();
    await page.getByText(/२०२६ डिसेम्बर/).first().waitFor();
    await page.getByRole("button", { name: "EN", exact: true }).click();

    // Release assignment and re-claim
    await page.getByRole("button", { name: "Release assignment", exact: true }).first().click();
    await page.getByText("Release this review assignment?").waitFor();
    await page.getByRole("button", { name: "Release", exact: true }).click();
    await page.getByText("Assignment released back to the available queue.").waitFor();
    await page.getByRole("button", { name: "Claim", exact: true }).click();
    await page.getByText("SENSITIVE_EVIDENCE_PASSAGE_MARKER").waitFor();

    // Decision outcome requires deliberate selection (Submit disabled until requirements met).
    const submitDecisionBtn = page.getByRole("button", { name: "Submit decision", exact: true });
    assert.equal(await submitDecisionBtn.isDisabled(), true);

    // Selecting correction_requested without reason/note keeps Submit disabled; live PII check alerts & disables Submit.
    await page.getByLabel("Decision outcome").selectOption("correction_requested");
    assert.equal(await submitDecisionBtn.isDisabled(), true);
    await page.getByLabel("Reason category").selectOption("conditional_framing_needed");
    assert.equal(await submitDecisionBtn.isDisabled(), true);
    await page.getByLabel("Practitioner note").fill("Email private@example.com");
    await page.getByText("Remove emails, calendar dates, or coordinates before submitting.").waitFor();
    assert.equal(await submitDecisionBtn.isDisabled(), true);

    // Clean note enables Submit -> triggers mocked 422 stale digest -> Reload evidence -> submit succeeds
    await page.getByLabel("Practitioner note").fill("Clarify conditional framing around Moon.");
    await page.getByLabel("Suggested corrected framing").fill("With accurate birth time, Moon sits in house 5.");
    assert.equal(await submitDecisionBtn.isDisabled(), false);
    await submitDecisionBtn.click();
    await page.getByRole("button", { name: "Reload evidence", exact: true }).waitFor();
    await page.getByRole("button", { name: "Reload evidence", exact: true }).click();
    await page.getByLabel("Decision outcome").selectOption("correction_requested");
    await page.getByLabel("Reason category").selectOption("conditional_framing_needed");
    await page.getByLabel("Practitioner note").fill("Clarify conditional framing around Moon.");
    await page.getByLabel("Suggested corrected framing").fill("With accurate birth time, Moon sits in house 5.");

    // Competing conflict 409 shows conflict error, then suspension 403 clears loaded evidence
    decideMode = "conflict";
    await page.getByRole("button", { name: "Submit decision", exact: true }).click();
    await page.getByText("This review changed status before your request completed. Review the refreshed list.").waitFor();

    decideMode = "suspend";
    await page.getByRole("button", { name: "Submit decision", exact: true }).click();
    await page.getByText("Review access is restricted").waitFor();
    assert.equal(await page.getByText("SENSITIVE_EVIDENCE_PASSAGE_MARKER").count(), 0);
    assert.equal(await page.getByText("f_moon").count(), 0);

    // Restore access, claim and decide, then verify the completed queue view.
    decideMode = "normal";
    queue[0].status = "submitted";
    queue[0].is_assigned_to_viewer = false;
    await page.getByRole("button", { name: "Check review access", exact: true }).click();
    await page.getByRole("button", { name: "Claim", exact: true }).click();
    await page.getByLabel("Decision outcome").selectOption("verified");
    await page.getByLabel("Reason category").selectOption("accurate_traditional");
    await page.getByRole("button", { name: "Submit decision", exact: true }).click();
    await page.getByText("Verification decision recorded without altering the public knowledge corpus.").waitFor();

    await page.getByRole("button", { name: "Back to queue", exact: true }).click();
    const completed = page.getByRole("button", { name: "My completed reviews", exact: true });
    await completed.press("Space");
    await page.getByRole("button", { name: "Inspect", exact: true }).first().waitFor();
    assert.equal(await page.getByRole("button", { name: "Inspect", exact: true }).count(), 2);
    assert.equal(await completed.getAttribute("aria-pressed"), "true");

    for (const outcome of ["correction_requested", "rejected"]) {
      // Reopen the synthetic scenario with a newly available assignment.
      Object.assign(queue[0], { status: "submitted", completed_at: null, assigned_at: null, is_assigned_to_viewer: false });
      await page.getByRole("button", { name: "Available queue", exact: true }).click();
      await page.getByRole("button", { name: "Claim", exact: true }).click();
      await page.getByLabel("Decision outcome").selectOption(outcome);
      await page.getByLabel("Reason category").selectOption("conditional_framing_needed");
      await page.getByLabel("Practitioner note").fill("The submitted claim needs a birth-time qualification.");
      if (outcome === "correction_requested") {
        await page.getByLabel("Suggested corrected framing").fill("With accurate birth time, Moon sits in house 5.");
      }
      await submitDecisionBtn.click();
      await page.getByText("Verification decision recorded without altering the public knowledge corpus.").waitFor();
      assert.equal(queue[0].status, outcome);
      await page.getByRole("button", { name: "Back to queue", exact: true }).click();
      await completed.press("Space");
      await page.getByRole("button", { name: "Inspect", exact: true }).first().waitFor();
    }

    assert.deepEqual(errors, []);
  } finally {
    await context?.close();
    if (recordingPath && recordingDir) await copyFile(recordingPath, path.join(recordingDir, "practitioner-review.webm"));
    await rm(profile, { recursive: true, force: true });
  }
});

test("admin oversight inspection, release, audit review labels, and account switch isolation", { timeout: 90_000 }, async () => {
  const browser = await chromium.launch();
  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, reducedMotion: "reduce" });
    const page = await context.newPage();
    const errors = attachErrorGuards(page);

    const admin = { id: UID_ADMIN, email: "admin@example.com", role: "admin", is_active: true, language: "en", created_at: NOW };
    const reviews = [
      {
        review_id: REV_1,
        submission_reason: "user_flagged",
        status: "assigned",
        language: "en",
        evidence_scope: "chart",
        evidence_schema_version: 1,
        evidence_sha256: SHA_1,
        is_assigned_to_viewer: false,
        assigned_at: NOW,
        completed_at: null,
        created_at: NOW,
      },
    ];
    const auditLogs = [
      "review:submit", "review:claim", "review:release", "review:decide",
      "review:cancel", "review:withdraw_consent", "review:purge_evidence",
    ].map((action, idx) => ({
      id: `88888888-8888-4888-8888-${String(idx + 1).padStart(12, "0")}`,
      actor_id: admin.id,
      action,
      target_type: action === "review:decide" ? "review_decision" : "review_item",
      target_id: REV_1,
      ip: null,
      metadata: {},
      created_at: NOW,
    }));

    await mockAcceptanceSignIn(context, admin);
    await context.route("http://localhost:8000/api/v1/admin/**", async (route) => {
      const req = route.request();
      const url = new URL(req.url());
      const limit = Number(url.searchParams.get("limit") ?? "20");
      const offset = Number(url.searchParams.get("offset") ?? "0");
      if (url.pathname === "/api/v1/admin/users") {
        return route.fulfill({ json: { items: [], total: 1, limit, offset } });
      }
      if (url.pathname === "/api/v1/admin/astrologers") {
        return route.fulfill({ json: { items: [], total: 0, limit, offset } });
      }
      if (url.pathname === "/api/v1/admin/audit") {
        return route.fulfill({ json: { items: auditLogs, total: auditLogs.length, limit, offset } });
      }
      if (url.pathname === "/api/v1/admin/reviews") {
        const status = url.searchParams.get("status");
        const filtered = status ? reviews.filter((r) => r.status === status) : reviews;
        return route.fulfill({ json: { items: filtered, total: filtered.length, limit, offset } });
      }
      if (url.pathname === `/api/v1/admin/reviews/${REV_1}`) {
        return route.fulfill({
          json: {
            ...reviews[0],
            evidence_available: true,
            evidence: makeEvidence(),
            consent_withdrawn_at: null,
            evidence_purged_at: null,
            decision: null,
          },
        });
      }
      if (url.pathname === `/api/v1/admin/reviews/${REV_1}/release`) {
        reviews[0].status = "submitted";
        reviews[0].assigned_at = null;
        return route.fulfill({ json: reviews[0] });
      }
      throw new Error(`Unhandled admin route ${req.method()} ${url.pathname}`);
    });

    await signInWithAcceptanceFixture(page, origin, "/admin", admin);
    await page.getByRole("button", { name: "Review oversight", exact: true }).click();
    await page.getByLabel("Status").selectOption("assigned");
    await page.getByRole("button", { name: "Inspect", exact: true }).click();
    await page.getByText("Synthetic offline test fixture text for house five Moon placement.").waitFor();
    assert.equal(await page.getByRole("button", { name: /Submit decision|Claim/i }).count(), 0);
    await checkResponsiveAndLocale(page, "admin-reviews", { en: "Review oversight", ne: "समीक्षा निरीक्षण" });

    await page.getByRole("button", { name: "Release assignment", exact: true }).click();
    await page.getByText("This returns an active astrologer assignment back to the submitted queue.").waitFor();
    await page.getByRole("button", { name: "Confirm action", exact: true }).click();
    await page.getByText("Assignment released back to submitted.").waitFor();

    // Verify all 7 review audit actions + targets render without "Other event" in EN & NE
    await page.getByRole("button", { name: "Audit logs", exact: true }).click();
    await page.getByText("Review decision recorded").waitFor();
    assert.equal(await page.getByText("Other event").count(), 0);
    if (process.env.KUNDALI_ACCEPTANCE_CONCISE !== "1") {
      await page.screenshot({ path: path.join(screenshotDir, "admin-audit-reviews-en-1440.png"), fullPage: true });
    }
    await page.getByRole("button", { name: "नेपाली", exact: true }).click();
    await page.getByText("समीक्षा निर्णय अभिलेख भयो").waitFor();
    assert.equal(await page.getByText("अन्य घटना").count(), 0);
    await page.screenshot({ path: path.join(screenshotDir, "admin-audit-reviews-ne-1440.png"), fullPage: true });

    // Account switching & stale response isolation on /user/reviews
    let signedIn = true;
    let currentUser = { id: UID_OWNER, email: "user-a@example.com", role: "user", is_active: true, language: "en", created_at: NOW };
    let releaseUserAResponse;
    const heldUserA = new Promise((resolve) => { releaseUserAResponse = resolve; });

    await context.unroute("**/api/auth/refresh");
    await context.route("**/api/auth/**", (route) => {
      const p = new URL(route.request().url()).pathname;
      if (p.endsWith("/logout")) {
        signedIn = false;
        return route.fulfill({ json: { local_cookie_cleared: true, backend_logout_request_completed: true, backend_revocation_state: "logout_request_accepted" } });
      }
      if (p.endsWith("/login")) {
        signedIn = true;
        currentUser = { id: UID_OWNER_B, email: "user-b@example.com", role: "user", is_active: true, language: "en", created_at: NOW };
        return route.fulfill({ json: mintSession(currentUser) });
      }
      return route.fulfill({ json: signedIn && currentUser ? mintSession(currentUser) : { authenticated: false } });
    });
    await context.unroute("http://localhost:8000/api/v1/**");
    await context.route("http://localhost:8000/api/v1/**", async (route) => {
      const url = new URL(route.request().url());
      if (url.pathname === "/api/v1/profiles") {
        return route.fulfill({ json: { items: [], total: 0, limit: 50, offset: 0 } });
      }
      if (url.pathname === "/api/v1/reviews") {
        const token = route.request().headers().authorization.split(" ")[1];
        const sub = JSON.parse(Buffer.from(token.split(".")[1], "base64url").toString()).sub;
        if (sub === UID_OWNER) {
          await heldUserA;
          return route.fulfill({
            json: {
              items: [{
                review_id: REV_1, submission_reason: "user_requested", status: "verified", language: "en",
                evidence_scope: "chart", snapshot_id: SNAP_ID, evidence_schema_version: 1, evidence_sha256: SHA_1,
                consent_granted_at: NOW, consent_withdrawn_at: null, evidence_purged_at: null, created_at: NOW,
                completed_at: NOW, cancelled_at: null,
                decision: { decision: "verified", reason_code: "accurate_traditional", reviewer_display_name: "USER_A_STALE_REVIEWER", reviewer_note: "USER_A_STALE_NOTE", proposed_text: null, decided_at: NOW, notes_redacted_at: null },
              }],
              total: 1, limit: 20, offset: 0,
            },
          });
        }
        return route.fulfill({ json: { items: [], total: 0, limit: 20, offset: 0 } });
      }
      throw new Error(`Unhandled switch route ${url.pathname}`);
    });

    await page.goto(`${origin}/user/reviews`);
    await page.getByText("Loading your reviews…").waitFor();
    await page.locator("header summary").click();
    await page.getByRole("button", { name: "Sign out", exact: true }).click();
    await page.getByText("Authentication Required to Manage Saved Profiles").waitFor();
    await page.goto(`${origin}/login?redirect=/user/reviews`);
    await page.getByLabel("Email address").fill("user-b@example.com");
    await page.getByLabel("Password").fill("StrongPassword2026!");
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await page.waitForURL(`${origin}/user/reviews`);
    await page.getByText("No reviews submitted yet").waitFor();
    releaseUserAResponse();
    await page.waitForTimeout(150);
    assert.equal(await page.getByText("USER_A_STALE_REVIEWER").count(), 0);
    assert.equal(await page.getByText("USER_A_STALE_NOTE").count(), 0);

    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
});
