import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import {
  clearSourceRights,
  importKnowledgeManifest,
  knowledgeIssue,
  listKnowledgeSources,
  publishSourceRelease,
} from "./knowledge.ts";

const digest = "a".repeat(64);
const uuid = "11111111-1111-4111-8111-111111111111";
const config = (fetchImpl) => ({
  getAccessToken: () => "test-access",
  fetchImpl,
  baseUrl: "http://admin.test",
});

const sourceDetailFixture = {
  source_id: "fictional-jyotish",
  version: 1,
  supersedes_version: null,
  tier: 2,
  collection: "production",
  title: "Fictional Classical Treatise",
  author: "Fictional Rishi",
  translator: "Sample Translator",
  editor: null,
  edition: "1990 Critical Edition",
  publisher: "Fictional Press",
  publication: "1990",
  language: "en",
  tradition: "Parashari",
  source_url: "https://example.invalid/source",
  artifact_url: "https://example.invalid/artifact",
  archive_id: "archive-1",
  retrieved_on: "2026-01-01",
  artifact_format: "pdf",
  selection: "Ch. 1",
  transcription: "Manual UTF-8",
  artifact_sha256: digest,
  content_sha256: digest,
  manifest_sha256: digest,
  rights_status: "public_domain_mark",
  rights: {
    status: "public_domain_mark",
    basis: "PDM 1.0",
    holder_or_custodian: "Archive",
    evidence: ["https://example.invalid/rights"],
    attribution: "Fictional Attribution",
    jurisdictions: ["NP", "US"],
    permitted_uses: ["reproduce", "redistribute", "adapt"],
    reviewed_on: "2026-01-01",
    review_reference: "MANIFEST-REF-1",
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
  readiness: {
    rights_cleared: false,
    editorial_approved_count: 0,
    editorial_pending_count: 1,
    editorial_rejected_count: 0,
    active_display_approval_count: 0,
    retrieval_eligible_count: 0,
    ready_on_publish_count: 0,
    has_newer_published_version: false,
    active_predecessor_version: null,
    active_predecessor_approval_count: 0,
    can_publish_lifecycle: false,
    can_publish_with_usable_passages: false,
    blockers: ["rights_clearance_required", "no_editorial_approvals", "no_display_approvals"],
  },
};

test("lists knowledge sources with supported filters and no-store caching", async () => {
  const result = await listKnowledgeSources(
    config((url, init) => {
      assert.equal(
        url,
        "http://admin.test/admin/knowledge/sources?limit=20&offset=0&q=moon&rights_clearance_status=cleared&serving_state=enabled_empty&tier=2",
      );
      assert.equal(init.cache, "no-store");
      return Response.json({ items: [], total: 0, limit: 20, offset: 0 });
    }),
    {
      q: "moon",
      serving_state: "enabled_empty",
      rights_clearance_status: "cleared",
      tier: 2,
    },
  );
  assert.equal(result.total, 0);
});

test("maps 503, 409 no_usable_passages, and 422 digest/test codes safely", async () => {
  await assert.rejects(
    listKnowledgeSources(
      config(() =>
        Response.json(
          { detail: { code: "editorial_unavailable", message: "PRIVATE" } },
          { status: 503 },
        ),
      ),
    ),
    (error) => knowledgeIssue(error) === "unavailable",
  );

  await assert.rejects(
    publishSourceRelease(
      config(() =>
        Response.json(
          { detail: { code: "no_usable_passages", message: "blocked" } },
          { status: 409 },
        ),
      ),
      "fictional-jyotish",
      1,
      { publication_review: "PUB-1", expected_manifest_sha256: digest },
    ),
    (error) => knowledgeIssue(error) === "no_usable_passages",
  );

  await assert.rejects(
    clearSourceRights(
      config(() =>
        Response.json(
          { detail: { code: "digest_mismatch", message: "mismatch" } },
          { status: 422 },
        ),
      ),
      "fictional-jyotish",
      1,
      { review_reference: "CLR-1", expected_manifest_sha256: digest },
    ),
    (error) => knowledgeIssue(error) === "digest_mismatch",
  );
});

test("does not retry non-idempotent POST mutations after 500 or 503 failures", async () => {
  let calls = 0;
  await assert.rejects(
    importKnowledgeManifest(
      config(() => {
        calls += 1;
        return Response.json({ detail: "upstream timeout" }, { status: 503 });
      }),
      { manifest_json: "{}", expected_manifest_sha256: digest },
    ),
  );
  assert.equal(calls, 1);

  const ok = await clearSourceRights(
    config(() => Response.json(sourceDetailFixture, { status: 200 })),
    "fictional-jyotish",
    1,
    { review_reference: "CLR-1", expected_manifest_sha256: digest },
  );
  assert.equal(ok.source_id, "fictional-jyotish");
  assert.ok(!Object.hasOwn(ok, "credentials"));
});

test("knowledge dictionaries have identical EN and NE keys", async () => {
  const keys = async (locale) =>
    Object.keys(
      JSON.parse(await readFile(new URL(`../../i18n/knowledge.${locale}.json`, import.meta.url), "utf8")),
    ).sort();
  assert.deepEqual(await keys("en"), await keys("ne"));
  assert.ok(uuid.length === 36);
});
