import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import { decideContribution, inspectPromotion, inspectRevision, listAcceptedContributions, listContributions, saveContributionFromReview, submitContribution, withdrawContribution } from "./contributions.ts";

const uuidReview = "33333333-3333-4333-8333-333333333301";

test("owner and editor send exact version, digest and attribution bindings", async () => {
  const calls = [];
  const capture = async (url, options) => {
    calls.push([new URL(url).pathname, new URL(url).search, options.method, options.body && JSON.parse(options.body)]);
    assert.equal(new Headers(options.headers).get("Authorization"), "Bearer test-access");
    return Response.json({});
  };
  const request = { config: { getAccessToken: () => "test-access", fetchImpl: capture }, signal: new AbortController().signal };
  const entry = { id: "synthetic-id", current_revision: 2, version: 6 };
  const revision = { revision: 2, rights: { digest: "a".repeat(64) } };
  await listContributions(request, false, 10);
  await listAcceptedContributions(request, 0);
  await inspectPromotion(request, entry);
  const original = { title: "Synthetic", language: "en", passage: "Original synthetic contribution.",
    applicability: { topic: "planet_general", planet: "Moon" }, limitations: "A traditional convention.", convention: null, reference: null };
  await saveContributionFromReview(request, uuidReview, original);
  await inspectRevision(request, entry);
  await submitContribution(request, entry, { terms_version: "academic-contribution-v1", attribution: "Synthetic contributor" });
  await decideContribution(request, entry, revision, "changes_requested", " Explain the condition. ");
  await withdrawContribution(request, entry);
  assert.deepEqual(calls, [
    ["/api/v1/astrologer/knowledge-contributions", "?offset=10", "GET", undefined],
    ["/api/v1/admin/knowledge/contributions/accepted", "?offset=0", "GET", undefined],
    ["/api/v1/admin/knowledge/contributions/accepted/synthetic-id/revisions/2", "", "GET", undefined],
    ["/api/v1/astrologer/knowledge-contributions/from-review", "", "POST", {
      review_id: uuidReview, content: original, standalone_confirmed: true,
    }],
    ["/api/v1/admin/knowledge/contributions/synthetic-id/revisions/2", "", "GET", undefined],
    ["/api/v1/astrologer/knowledge-contributions/synthetic-id/submit", "", "POST", {
      version: 6, terms_version: "academic-contribution-v1", attribution: "Synthetic contributor",
      original_authorship: true, submission_rights: true, scope_consent: true, attribution_consent: true,
    }],
    ["/api/v1/admin/knowledge/contributions/synthetic-id/decisions", "", "POST", {
      revision: 2, digest: revision.rights.digest, decision: "changes_requested", reason: "Explain the condition.",
    }],
    ["/api/v1/astrologer/knowledge-contributions/synthetic-id/withdraw", "", "POST", { version: 6 }],
  ]);
});

test("both contribution workspaces have complete locale dictionaries", async () => {
  const load = async (locale) => JSON.parse(await readFile(new URL(`../../i18n/contribution.${locale}.json`, import.meta.url), "utf8"));
  const [en, ne] = await Promise.all([load("en"), load("ne")]);
  assert.deepEqual(Object.keys(en).sort(), Object.keys(ne).sort());
  for (const key of Object.keys(en)) {
    assert.ok(en[key].trim() && ne[key].trim(), key);
    assert.deepEqual(en[key].match(/\{\w+\}/g), ne[key].match(/\{\w+\}/g), key);
  }
});
