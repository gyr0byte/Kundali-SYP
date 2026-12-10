import type { ReviewableClaim } from "./chat.ts";
import { ApiClientError, apiRequest, type ApiClientConfig } from "./client.ts";

export const reportReasons = [
  "incorrect_calculation", "incorrect_interpretation", "irrelevant_citation", "unsupported_claim",
  "unsafe_content", "privacy_concern", "other",
] as const;
export const reportStatuses = ["submitted", "confirmed", "dismissed", "resolved", "withdrawn"] as const;
export const decisionReasons = {
  confirmed: ["finding_recorded"],
  dismissed: ["insufficient_evidence", "duplicate_issue", "outside_scope"],
  resolved: ["addressed", "no_action_needed"],
} as const;
export type Scope = "answer" | "citation";
export type Reason = typeof reportReasons[number];
export type ReportStatus = typeof reportStatuses[number];
export type Decision = keyof typeof decisionReasons;
export type DecisionReason = typeof decisionReasons[Decision][number];
export type EvidenceState = "reconstructed" | "reason_only" | "unavailable" | "withdrawn";
export type ReportSelection =
  | { kind: "saved"; conversation_id: string; turn_id: string; part_id: "part-1" | "part-2" | "part-3" }
  | { kind: "unsaved"; language: "en" | "ne"; snapshot_id: string | null; claim: ReviewableClaim };
export type PreviewInput = { scope: Scope; reason: Reason; include_evidence: boolean; selection: ReportSelection | null };
export type Evidence = {
  language: "en" | "ne"; answer: string | null; conditional: boolean | null; engine_version: string | null;
  citation: { citation_id: string; title: string; source_version: number; language: string; passage: string; content_sha256: string } | null;
};
export type Preview = {
  scope: Scope; reason: Reason; evidence_state: EvidenceState; evidence: Evidence | null; binding: string;
  retention_days: number;
};
export type ReportSummary = {
  report_id: string; scope: Scope; reason: Reason; status: ReportStatus;
  revision: number; created_at: string; expires_at: string;
  withdrawn_at: string | null; confirmed_at: string | null; decided_at: string | null;
  decision_reason: DecisionReason | null;
};
export type ReportView = ReportSummary & { evidence_state: EvidenceState; evidence_id: string | null; evidence: Evidence | null };
type ReportPage = { items: ReportSummary[]; next_offset: number | null };
type Context = { config: ApiClientConfig; signal: AbortSignal };

const record = (value: unknown): value is Record<string, unknown> => Boolean(value && typeof value === "object" && !Array.isArray(value));
const str = (value: unknown, max: number): value is string => typeof value === "string" && value.length > 0 && value.length <= max;
const uuid = (value: unknown): value is string =>
  typeof value === "string" && /^[a-f\d]{8}-(?:[a-f\d]{4}-){3}[a-f\d]{12}$/i.test(value);
const digest = (value: unknown): value is string => typeof value === "string" && /^[a-f\d]{64}$/.test(value);
const member = <T extends string>(set: readonly T[], value: unknown): value is T => set.some((item) => item === value);
const integer = (value: unknown, min: number, max: number): value is number =>
  typeof value === "number" && Number.isSafeInteger(value) && value >= min && value <= max;
const date = (value: unknown): value is string => str(value, 60) && Number.isFinite(Date.parse(value));
const scopes = ["answer", "citation"] as const;
const evidenceStates = ["reconstructed", "reason_only", "unavailable", "withdrawn"] as const;

function isEvidence(value: unknown): value is Evidence {
  if (!record(value) || !member(["en", "ne"], value.language) ||
    !(value.answer === null || str(value.answer, 400)) ||
    !(value.conditional === null || typeof value.conditional === "boolean") ||
    !(value.engine_version === null || str(value.engine_version, 100))) return false;
  const citation = value.citation;
  return citation === null ? value.answer !== null : record(citation) &&
    str(citation.citation_id, 160) && str(citation.title, 250) && str(citation.language, 40) &&
    integer(citation.source_version, 1, 2147483647) && str(citation.passage, 1200) && digest(citation.content_sha256);
}

function isSummary(value: unknown): value is ReportSummary {
  return record(value) && uuid(value.report_id) && member(scopes, value.scope) &&
    member(reportReasons, value.reason) && member(reportStatuses, value.status) &&
    integer(value.revision, 1, 2147483647) && date(value.created_at) && date(value.expires_at) &&
    [value.withdrawn_at, value.confirmed_at, value.decided_at].every((part) => part === null || date(part)) &&
    (value.decision_reason === null || member(Object.values(decisionReasons).flat(), value.decision_reason));
}

function hasSharedEvidence(value: Record<string, unknown>): boolean {
  return member(evidenceStates, value.evidence_state) && (value.evidence_state === "reconstructed"
    ? isEvidence(value.evidence) : value.evidence === null);
}

function checked<T>(value: unknown, check: (value: unknown) => value is T): T {
  if (!check(value)) throw new Error("Invalid moderation response");
  return value;
}

export async function previewReport(context: Context, body: PreviewInput): Promise<Preview> {
  return checked(await apiRequest<unknown>("/reports/preview", { ...context, method: "POST", body }),
    (value): value is Preview => record(value) && member(scopes, value.scope) && member(reportReasons, value.reason) &&
      hasSharedEvidence(value) && digest(value.binding) && integer(value.retention_days, 1, 30));
}

export async function submitReport(context: Context, body: PreviewInput & {
  request_id: string; preview_binding: string; consent_granted: true;
}): Promise<ReportSummary> {
  return checked(await apiRequest<unknown>("/reports", { ...context, method: "POST", body }), isSummary);
}

function path(admin: boolean): string {
  return admin ? "/admin/moderation" : "/reports";
}

function itemPath(admin: boolean, id: string): string {
  if (!uuid(id)) throw new Error("Invalid report ID");
  return `${path(admin)}/${id}`;
}

export async function listReports(context: Context, admin: boolean, offset: number, status = "", reason = ""): Promise<ReportPage> {
  const params = new URLSearchParams({ offset: String(offset), limit: "10" });
  if (admin && member(reportStatuses, status)) params.set("status", status);
  if (admin && member(reportReasons, reason)) params.set("reason", reason);
  return checked(await apiRequest<unknown>(`${path(admin)}?${params}`, context),
    (value): value is ReportPage => record(value) && Array.isArray(value.items) &&
      value.items.length <= 20 && value.items.every(isSummary) &&
      (value.next_offset === null || integer(value.next_offset, 1, 1000)));
}

export async function getReport(context: Context, admin: boolean, id: string): Promise<ReportView> {
  return checked(await apiRequest<unknown>(itemPath(admin, id), context),
    (value): value is ReportView => record(value) && hasSharedEvidence(value) &&
      (value.evidence_state === "reconstructed" ? uuid(value.evidence_id) : value.evidence_id === null) &&
      isSummary(value));
}

export async function withdrawReport(context: Context, report: ReportView): Promise<ReportSummary> {
  return checked(await apiRequest<unknown>(`${itemPath(false, report.report_id)}/withdraw`,
    { ...context, method: "POST", body: { expected_revision: report.revision } }), isSummary);
}

export async function decideReport(context: Context, report: ReportView, decision: Decision, reason: DecisionReason): Promise<ReportSummary> {
  return checked(await apiRequest<unknown>(`${itemPath(true, report.report_id)}/decisions`, {
    ...context, method: "POST", body: {
      expected_revision: report.revision, expected_evidence_id: report.evidence_id, decision, reason,
    },
  }), isSummary);
}

export function reportIssue(error: unknown) {
  if (!(error instanceof ApiClientError)) return "unavailable";
  if (error.status === 401) return "expired";
  if (error.status === 403) return "forbidden";
  if (error.status === 404) return "missing";
  if (error.status === 429) return "limited";
  if (error.status === 409) {
    if (error.message === "report_duplicate") return "duplicate";
    if (error.message === "report_limit") return "limit";
    return "stale";
  }
  return "unavailable";
}
