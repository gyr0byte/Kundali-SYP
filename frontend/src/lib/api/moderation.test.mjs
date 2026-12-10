import assert from "node:assert/strict";
import { test } from "node:test";
import { decideReport, getReport, listReports, previewReport, submitReport, withdrawReport } from "./moderation.ts";

const id = "11111111-1111-4111-8111-111111111101";
const binding = "a".repeat(64);
const now = "2026-12-10T10:00:00Z";
const summary = {
  report_id: id, scope: "answer", reason: "other", status: "submitted",
  revision: 1, created_at: now, expires_at: "2027-01-09T10:00:00Z",
  withdrawn_at: null, confirmed_at: null, decided_at: null, decision_reason: null,
};
const details = { ...summary, evidence: null, evidence_id: null, evidence_state: "reason_only" };
const preview = { scope: "answer", reason: "other", binding, evidence: null, evidence_state: "reason_only", retention_days: 30 };
const draft = { scope: "answer", reason: "other", include_evidence: false, selection: null };
const context = (path, method, result, payload) => {
  const signal = new AbortController().signal;
  return { signal, config: { baseUrl: "http://api.test", getAccessToken: () => "mock",
    fetchImpl: async (url, init) => {
      assert.equal(url, `http://api.test${path}`);
      assert.equal(init.method, method);
      assert.equal(init.cache, "no-store");
      assert.equal(init.signal, signal);
      if (payload) assert.deepEqual(JSON.parse(init.body), payload);
      return Response.json(result);
    },
  } };
};

test("moderation API preserves consent, private scope and revision checks", async () => {
  assert.deepEqual(await previewReport(context("/reports/preview", "POST", preview, draft), draft), preview);
  const submit = { ...draft, request_id: id, preview_binding: binding, consent_granted: true };
  assert.deepEqual(await submitReport(context("/reports", "POST", summary, submit), submit), summary);
  const queued = { items: [summary], next_offset: null };
  assert.deepEqual(await listReports(context("/admin/moderation?offset=0&limit=10&status=submitted&reason=other",
    "GET", queued), true, 0, "submitted", "other"), queued);
  assert.deepEqual(await getReport(context(`/reports/${id}`, "GET", details), false, id), details);
  const close = { expected_revision: 1 };
  await withdrawReport(context(`/reports/${id}/withdraw`, "POST", summary, close), details);
  const judgment = { ...close, expected_evidence_id: null, decision: "dismissed", reason: "insufficient_evidence" };
  await decideReport(context(`/admin/moderation/${id}/decisions`, "POST", summary, judgment),
    details, "dismissed", "insufficient_evidence");
});

test("moderation client rejects malformed or inconsistent evidence states", async () => {
  await assert.rejects(getReport(context(`/reports/${id}`, "GET", { ...details, evidence_state: "reconstructed" }), false, id));
  await assert.rejects(getReport(context(`/reports/${id}`, "GET", { ...details, revision: 0 }), false, id));
  await assert.rejects(previewReport(context("/reports/preview", "POST", { ...preview, retention_days: 31 }, draft), draft));
});
