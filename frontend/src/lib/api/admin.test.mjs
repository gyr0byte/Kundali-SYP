import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import { adminIssue, fetchAdminRecords, fetchAdminTotals, submitAdminAction } from "./admin.ts";
import { getCalculationQuality, parseCalculationQuality } from "./calculation-quality.ts";
import { getAIQuality, parseAIQuality } from "./ai-quality.ts";

const id = "11111111-1111-4111-8111-111111111111";
const config = (fetchImpl) => ({ getAccessToken: () => "test-access", fetchImpl, baseUrl: "http://admin.test" });
const page = (items = [], total = 0, limit = 20, offset = 0) => ({ items, total, limit, offset });

test("AI quality reads the fixed no-store endpoint and validates the artifact", async () => {
  for (const status of ["missing", "invalid", "unsupported_version"]) {
    const payload = { status, report: null, stale_reasons: [] };
    assert.deepEqual(await getAIQuality(config((url, init) => {
      assert.equal(url, "http://admin.test/admin/ai-quality");
      assert.equal(init.method, "GET");
      assert.equal(init.cache, "no-store");
      return Response.json(payload);
    }), new AbortController().signal), payload);
  }
  assert.throws(() => parseAIQuality({ status: "stale", report: null, stale_reasons: ["code"] }));
  if (!process.env.KUNDALI_AI_QUALITY_ARTIFACT) return;
  const { report } = JSON.parse(await readFile(process.env.KUNDALI_AI_QUALITY_ARTIFACT, "utf8"));
  assert.equal(parseAIQuality({ status: "current", report, stale_reasons: [] }).report, report);
  assert.equal(parseAIQuality({ status: "stale", report, stale_reasons: ["engine"] }).status, "stale");
  report.legacy.intent.numerator = report.legacy.intent.denominator + 1;
  assert.throws(() => parseAIQuality({ status: "current", report, stale_reasons: [] }));
});

test("calculation quality reads one fixed private report endpoint", async () => {
  for (const status of ["missing", "invalid", "unsupported_version"]) {
    const expected = { status, report: null, stale_reasons: [] };
    const result = await getCalculationQuality(config((url, init) => {
      assert.equal(url, "http://admin.test/admin/calculation-quality");
      assert.equal(init.method, "GET");
      assert.equal(init.cache, "no-store");
      return Response.json(expected);
    }), new AbortController().signal);
    assert.deepEqual(result, expected);
  }
  assert.throws(() => parseCalculationQuality({ status: "stale", report: null, stale_reasons: [] }));
  assert.throws(() => parseCalculationQuality({ status: "missing", report: {}, stale_reasons: ["invalid code"] }));
});

test("calculations validate generated evidence and reject incoherent denominators", {
  skip: !process.env.KUNDALI_QUALITY_ARTIFACT,
}, async () => {
  const { report } = JSON.parse(await readFile(process.env.KUNDALI_QUALITY_ARTIFACT, "utf8"));
  assert.equal(parseCalculationQuality({ status: "current", report, stale_reasons: [] }).report, report);
  assert.equal(parseCalculationQuality({ status: "stale", report, stale_reasons: ["fixture"] }).status, "stale");
  const invalid = structuredClone(report);
  invalid.evidence.summaries[0].comparable++;
  assert.throws(() => parseCalculationQuality({ status: "current", report: invalid, stale_reasons: [] }));
});

test("sends only supported filters and pagination on each collection", async () => {
  const cases = [
    [{ section: "users", role: "admin", active: false }, "/admin/users?limit=20&offset=40&role=admin&is_active=false"],
    [{ section: "astrologers", status: "pending" }, "/admin/astrologers?limit=20&offset=40&status=pending"],
    [{ section: "audit" }, "/admin/audit?limit=20&offset=40"],
  ];
  for (const [query, path] of cases) {
    const result = await fetchAdminRecords(config((url, init) => {
      assert.equal(url, "http://admin.test" + path);
      assert.equal(init.cache, "no-store");
      return Response.json(page([], 45, 20, 40));
    }), query, 20, 40);
    assert.equal(result.page.total, 45);
  }
});

test("projects audit fields and removes arbitrary metadata, private references and unknown event text", async () => {
  const records = await fetchAdminRecords(config(() => Response.json(page([
    {
      id, actor_id: id, created_at: "2026-01-01T00:00:00Z", action: "raw private input",
      target_type: "birth_profile", target_id: id, ip: "private IP", metadata: { birth_date: "private date" },
    },
    {
      id, actor_id: id, created_at: "2026-01-01T00:00:00Z", action: "review:decide",
      target_type: "review_item", target_id: id, ip: "private IP", metadata: { reviewer_note: "private note" },
    },
    {
      id, actor_id: id, created_at: "2026-01-01T00:00:00Z", action: "knowledge:source_publish",
      target_type: "knowledge_source", target_id: "bphs-v1@1", ip: "private IP", metadata: { publication_review: "internal note" },
    },
    {
      id, actor_id: id, created_at: "2026-01-01T00:00:00Z", action: "knowledge:display_approve",
      target_type: "knowledge_display_approval", target_id: id, ip: "private IP",
    },
  ], 4))), { section: "audit" }, 20, 0);
  assert.deepEqual(records.page.items[0], {
    id, actor_id: id, created_at: "2026-01-01T00:00:00Z", action: "other", target_type: "birth_profile", target_id: null,
  });
  assert.deepEqual(records.page.items[1], {
    id, actor_id: id, created_at: "2026-01-01T00:00:00Z", action: "review:decide", target_type: "review_item", target_id: id,
  });
  assert.deepEqual(records.page.items[2], {
    id, actor_id: id, created_at: "2026-01-01T00:00:00Z", action: "knowledge:source_publish", target_type: "knowledge_source", target_id: "bphs-v1@1",
  });
  assert.deepEqual(records.page.items[3], {
    id, actor_id: id, created_at: "2026-01-01T00:00:00Z", action: "knowledge:display_approve", target_type: "knowledge_display_approval", target_id: id,
  });
});

test("omits astrologer application free text and uses backend totals independently of row count", async () => {
  const records = await fetchAdminRecords(config(() => Response.json(page([{
    user_id: id, display_name: "Reviewer", tradition: "Vedic", status: "pending", credentials: "private",
  }], 1))), { section: "astrologers" }, 20, 0);
  assert.ok(!Object.hasOwn(records.page.items[0], "credentials"));
  const totals = await fetchAdminTotals(config((value) => {
    const url = new URL(value);
    assert.equal(url.searchParams.get("limit"), "1");
    if (url.pathname.endsWith("/astrologers")) assert.equal(url.searchParams.get("status"), "pending");
    return Response.json(page([], { users: 44, astrologers: 16, audit: 91 }[url.pathname.split("/").at(-1)], 1));
  }));
  assert.deepEqual(totals, [44, 16, 91]);
});

test("all mutations use POST and accept empty 204 responses", async () => {
  for (const [action, group] of [["deactivate", "users"], ["reactivate", "users"], ["approve", "astrologers"], ["suspend", "astrologers"]]) {
    await submitAdminAction(config((url, init) => {
      assert.equal(url, `http://admin.test/admin/${group}/${id}/${action}`);
      assert.equal(init.method, "POST");
      assert.equal(init.body, undefined);
      return new Response(null, { status: 204 });
    }), action, id);
  }
});

test("maps backend protections and stale records without releasing exception text", async () => {
  for (const [status, detail, issue] of [
    [400, "Cannot deactivate your own account", "protected"],
    [400, "Cannot deactivate the last admin", "protected"],
    [404, "User not found", "stale"],
    [403, "Insufficient permissions", "forbidden"],
    [401, "Expired token", "expired"],
    [500, "private detail", "failed"],
  ]) {
    await assert.rejects(submitAdminAction(config(() => Response.json({ detail }, { status })), "deactivate", id),
      (error) => adminIssue(error) === issue);
  }
});

test("admin dictionaries contain the same message keys", async () => {
  const keys = async (locale) => Object.keys(JSON.parse(await readFile(
    new URL(`../../i18n/admin.${locale}.json`, import.meta.url), "utf8"
  ))).sort();
  assert.deepEqual(await keys("en"), await keys("ne"));
});
