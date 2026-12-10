import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import {
  claimReview,
  cancelMyReview,
  createScopedAuthConfig,
  decideReview,
  getAdminReviewDetail,
  getMyReview,
  getReviewerDetail,
  listAdminReviews,
  listMyReviews,
  listReviewQueue,
  readPractitionerStats,
  releaseAdminReview,
  releaseReview,
  reviewIssue,
  submitReview,
  validateDecisionInput,
  withdrawMyReviewConsent,
} from "./reviews.ts";
import { formatReviewNumber, formatReviewTimestamp } from "../reviews/format.ts";

const UUID1 = "11111111-1111-4111-8111-111111111111";
const UUID2 = "22222222-2222-4222-8222-222222222222";
const UUID3 = "33333333-3333-4333-8333-333333333333";
const SHA = "a".repeat(64);
const CSHA = "b".repeat(64);
const NOW = "2026-12-01T10:00:00Z";

test("reads personal review statistics without an identity parameter or browser cache", async () => {
  const signal = new AbortController().signal;
  const configFor = (json) => ({
    baseUrl: "https://review.test/api/v1",
    getAccessToken: async () => "synthetic",
    fetchImpl: async (url, init) => {
      assert.equal(url, "https://review.test/api/v1/review/stats");
      assert.equal(init.method, "GET");
      assert.equal(init.cache, "no-store");
      assert.equal(init.credentials, "omit");
      assert.equal(init.headers.Authorization, "Bearer synthetic");
      assert.equal(init.signal, signal);
      return Response.json(json);
    },
  });
  const sample = { reviewed: 3, verified: 1, corrections: 2, rejected: 0, approval_rate_basis_points: 3333 };
  assert.deepEqual(await readPractitionerStats(configFor(sample), signal), sample);
  const rounded = { ...sample, verified: 2, corrections: 1, approval_rate_basis_points: 6667 };
  assert.deepEqual(await readPractitionerStats(configFor(rounded), signal), rounded);
  const empty = { ...sample, reviewed: 0, verified: 0, corrections: 0, approval_rate_basis_points: null };
  assert.deepEqual(await readPractitionerStats(configFor(empty), signal), empty);
  for (const invalid of [
    { ...sample, reviewed: 4 }, { ...sample, verified: -1 }, { ...sample, corrections: 1.5 },
    { ...sample, approval_rate_basis_points: 3334 }, { ...sample, approval_rate_basis_points: null },
    { ...sample, approval_rate_basis_points: 10001 }, { ...empty, approval_rate_basis_points: 0 },
  ]) await assert.rejects(readPractitionerStats(configFor(invalid), signal));
});

const submitterItem = {
  review_id: UUID1,
  submission_reason: "user_requested",
  status: "submitted",
  language: "en",
  evidence_scope: "chart",
  snapshot_id: UUID2,
  evidence_schema_version: 1,
  evidence_sha256: SHA,
  consent_granted_at: NOW,
  consent_withdrawn_at: null,
  evidence_purged_at: null,
  created_at: NOW,
  completed_at: null,
  cancelled_at: null,
  decision: null,
};

const queueItem = {
  review_id: UUID1,
  submission_reason: "user_requested",
  status: "assigned",
  language: "en",
  evidence_scope: "chart",
  evidence_schema_version: 1,
  evidence_sha256: SHA,
  is_assigned_to_viewer: true,
  assigned_at: NOW,
  completed_at: null,
  created_at: NOW,
};

const detailItem = {
  ...queueItem,
  evidence_available: true,
  evidence: {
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
        passage_text: "Synthetic offline test fixture text for house five Moon placement.",
        content_sha256: CSHA,
      },
    ],
    claim: {
      kind: "interpretation",
      target: { topic: "planet_in_house", planet: "Moon", house: 5 },
      claim_text: "Moon is placed in the fifth house.",
      rendered_answer: "Moon is placed in the fifth house.",
      disclaimer: "Astronomical calculation; traditional meanings are for reflection.",
      conditional: false,
      citation_id: "synthetic-fixture@1/moon-house-5@1",
    },
  },
  consent_withdrawn_at: null,
  evidence_purged_at: null,
  decision: null,
};

const cfg = (fetchImpl) => ({
  baseUrl: "http://api.test/api/v1",
  getAccessToken: async () => "test-token",
  fetchImpl,
});

test("supports all 13 review operations across submitter, astrologer, and admin routes", async () => {
  const seen = [];
  const c = cfg(async (url, init) => {
    const parsed = new URL(url);
    seen.push([init.method, `${parsed.pathname}${parsed.search}`]);
    assert.equal(init.credentials, "omit");
    assert.equal(init.cache, "no-store");
    const p = parsed.pathname;
    if (p === "/api/v1/reviews" && init.method === "POST") {
      return Response.json(submitterItem, { status: 201 });
    }
    if (p === "/api/v1/reviews" && init.method === "GET") {
      return Response.json({ items: [submitterItem], total: 1, limit: 20, offset: 0 });
    }
    if (p.startsWith("/api/v1/reviews/")) {
      return Response.json(submitterItem);
    }
    if (p === "/api/v1/review/queue" || p === "/api/v1/admin/reviews") {
      return Response.json({ items: [queueItem], total: 1, limit: 20, offset: 0 });
    }
    if (p.endsWith("/release")) {
      return Response.json({ ...queueItem, status: "submitted", is_assigned_to_viewer: false });
    }
    if (p.endsWith("/decide")) {
      return Response.json({
        ...detailItem,
        status: "verified",
        completed_at: NOW,
        decision: {
          decision_id: UUID3,
          decision: "verified",
          reason_code: "accurate_traditional",
          reviewer_note: "Matches house placement.",
          proposed_text: null,
          evidence_schema_version: 1,
          evidence_sha256: SHA,
          decided_at: NOW,
          notes_redacted_at: null,
          decided_by_viewer: true,
        },
      });
    }
    return Response.json(detailItem);
  });

  await submitReview(c, {
    consent_granted: true,
    submission_reason: "user_requested",
    language: "en",
    snapshot_id: UUID2,
    claim: { kind: "chart_fact", fact_id: "f_moon", target: { topic: "planet_in_house", planet: "Moon", house: 5 }, certainty: "exact" },
  });
  await listMyReviews(c, { limit: 20, offset: 0 });
  await getMyReview(c, UUID1);
  await cancelMyReview(c, UUID1);
  await withdrawMyReviewConsent(c, UUID1);
  await listReviewQueue(c, { statuses: ["submitted", "assigned"], limit: 20, offset: 0 });
  await getReviewerDetail(c, UUID1);
  await claimReview(c, UUID1);
  await releaseReview(c, UUID1);
  await decideReview(c, UUID1, {
    decision: "verified",
    expected_evidence_sha256: SHA,
    reason_code: "accurate_traditional",
    reviewer_note: "Matches house placement.",
  });
  await listAdminReviews(c, { statuses: ["assigned"], limit: 20, offset: 0 });
  await getAdminReviewDetail(c, UUID1);
  await releaseAdminReview(c, UUID1);

  assert.deepEqual(seen, [
    ["POST", "/api/v1/reviews"],
    ["GET", "/api/v1/reviews?limit=20&offset=0"],
    ["GET", `/api/v1/reviews/${UUID1}`],
    ["POST", `/api/v1/reviews/${UUID1}/cancel`],
    ["POST", `/api/v1/reviews/${UUID1}/withdraw-consent`],
    ["GET", "/api/v1/review/queue?limit=20&offset=0&status=submitted&status=assigned"],
    ["GET", `/api/v1/review/${UUID1}`],
    ["POST", `/api/v1/review/${UUID1}/claim`],
    ["POST", `/api/v1/review/${UUID1}/release`],
    ["POST", `/api/v1/review/${UUID1}/decide`],
    ["GET", "/api/v1/admin/reviews?limit=20&offset=0&status=assigned"],
    ["GET", `/api/v1/admin/reviews/${UUID1}`],
    ["POST", `/api/v1/admin/reviews/${UUID1}/release`],
  ]);
});

test("rejects malformed shapes, mismatched pagination, and does not auto-retry mutations on network errors", async () => {
  await assert.rejects(
    listReviewQueue(cfg(() => Response.json({ items: [], total: 0, limit: 10, offset: 0 })), { limit: 20, offset: 0 }),
    /Mismatched pagination/,
  );
  await assert.rejects(
    getReviewerDetail(cfg(() => Response.json({ ...detailItem, evidence: { ...detailItem.evidence, scope: "general" } })), UUID1),
    /Invalid general evidence/,
  );

  let attempts = 0;
  await assert.rejects(
    claimReview(cfg(async () => {
      attempts += 1;
      throw new TypeError("network reset");
    }), UUID1),
    (err) => reviewIssue(err) === "network",
  );
  assert.equal(attempts, 1);
});

test("maps 401, 403, 404, 409, 413, and 422 subcodes accurately", async () => {
  const cases = [
    [401, { detail: "Expired" }, "session"],
    [403, { detail: "Forbidden" }, "forbidden"],
    [404, { detail: "Item not found" }, "notFound"],
    [409, { detail: "Already claimed" }, "conflict"],
    [413, { code: "request_too_large", detail: "Too large" }, "tooLarge"],
    [422, { detail: { code: "consent_required", message: "Consent required" } }, "consentRequired"],
    [422, { detail: { code: "invalid_evidence", message: "expected_evidence_sha256 mismatch" } }, "staleDigest"],
    [422, { detail: { code: "invalid_evidence", message: "Unapproved citation" } }, "invalidEvidence"],
    [422, { detail: [{ msg: "Field required" }] }, "validation"],
  ];
  for (const [status, body, expected] of cases) {
    await assert.rejects(
      decideReview(cfg(() => Response.json(body, { status })), UUID1, {
        decision: "verified",
        expected_evidence_sha256: SHA,
      }),
      (err) => reviewIssue(err) === expected,
    );
  }
});

test("validates decision inputs and scopes tokens strictly to active account", async () => {
  assert.equal(validateDecisionInput({ decision: "", reason_code: "", reviewer_note: "", proposed_text: "" }), "decisionRequired");
  assert.equal(validateDecisionInput({ decision: "verified", reason_code: "", reviewer_note: "", proposed_text: "" }), null);
  assert.equal(validateDecisionInput({ decision: "rejected", reason_code: "", reviewer_note: "Bad", proposed_text: "" }), "reasonRequired");
  assert.equal(validateDecisionInput({ decision: "correction_requested", reason_code: "wrong_rule", reviewer_note: "", proposed_text: "" }), "noteRequired");
  assert.equal(validateDecisionInput({ decision: "rejected", reason_code: "wrong_rule", reviewer_note: "Ok", proposed_text: "Text" }), "proposedDisallowed");
  assert.equal(validateDecisionInput({ decision: "correction_requested", reason_code: "wrong_rule", reviewer_note: "Contact user@example.com", proposed_text: "" }), "personalInfo");
  assert.equal(validateDecisionInput({ decision: "correction_requested", reason_code: "wrong_rule", reviewer_note: "Born 1995-04-12", proposed_text: "" }), "personalInfo");
  assert.equal(validateDecisionInput({ decision: "correction_requested", reason_code: "wrong_rule", reviewer_note: "See https://example.com", proposed_text: "" }), "linksDisallowed");

  let activeUser = "user-a";
  const controller = new AbortController();
  const scoped = createScopedAuthConfig(
    {
      getSnapshot: () => ({ isAuthenticated: true, user: { id: activeUser } }),
      getAccessToken: async () => "token-a",
      onUnauthorizedRefresh: async () => "token-b",
    },
    "user-a",
    controller.signal,
  );
  assert.equal(await scoped.getAccessToken?.(), "token-a");
  activeUser = "user-b";
  assert.equal(await scoped.getAccessToken?.(), null);
});

test("all review, astrologer, and admin EN/NE dictionaries have strict key parity", async () => {
  const flatten = (node, prefix = "") => Object.entries(node).flatMap(([k, v]) => {
    const key = prefix ? `${prefix}.${k}` : k;
    return v && typeof v === "object" && !Array.isArray(v) ? flatten(v, key) : [key];
  }).sort();
  for (const filePair of [
    ["../../i18n/en.json", "../../i18n/ne.json"],
    ["../../i18n/astrologer.en.json", "../../i18n/astrologer.ne.json"],
    ["../../i18n/admin.en.json", "../../i18n/admin.ne.json"],
  ]) {
    const a = JSON.parse(await readFile(new URL(filePair[0], import.meta.url), "utf8"));
    const b = JSON.parse(await readFile(new URL(filePair[1], import.meta.url), "utf8"));
    assert.deepEqual(flatten(a), flatten(b), `Dictionary mismatch in ${filePair[0]}`);
  }
});

test("formats review timestamps and numbers deterministically in English and Nepali", () => {
  assert.equal(formatReviewNumber(1200, "en"), "1,200");
  assert.equal(formatReviewNumber(1200, "ne"), "१,२००");
  assert.equal(formatReviewTimestamp(null, "en", "—"), "—");
  assert.match(formatReviewTimestamp(NOW, "en", "—"), /2026/);
  assert.match(formatReviewTimestamp(NOW, "ne", "—"), /^२०२६ डिसेम्बर १, [०-९]{2}:[०-९]{2}$/);
});
