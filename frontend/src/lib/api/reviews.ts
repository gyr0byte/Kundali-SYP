import {
  isChatTarget,
  type ChatClaimKind,
  type ChatCertainty,
  type ChatTarget,
  type ReviewableClaim,
} from "./chat.ts";
import { ApiClientError, apiRequest, type ApiClientConfig } from "./client.ts";
import type { AyanamshaMode, Locale, NodeType, ProvenanceDisplayStatus } from "../kundali/types.ts";

export type ReviewPlanet = (typeof PLANETS)[number];
export type ReviewZodiacSign = (typeof SIGNS)[number];

export const REVIEW_SUBMISSION_REASONS = ["user_requested", "user_flagged"] as const;
export const REVIEW_STATUSES = [
  "submitted",
  "assigned",
  "verified",
  "correction_requested",
  "rejected",
  "cancelled",
] as const;
export const REVIEW_EVIDENCE_SCOPES = ["general", "chart"] as const;
export const REVIEW_DECISIONS = ["verified", "correction_requested", "rejected"] as const;
export const REVIEW_REASON_CODES = [
  "accurate_traditional",
  "conditional_framing_needed",
  "wrong_rule",
  "misapplied_fact",
  "tone_or_safety",
  "unsupported_claim",
  "citation_mismatch",
] as const;

export const MAX_REVIEWER_NOTE_CHARS = 1000;
export const MAX_PROPOSED_TEXT_CHARS = 1200;

export type ReviewSubmissionReason = (typeof REVIEW_SUBMISSION_REASONS)[number];
export type ReviewStatus = (typeof REVIEW_STATUSES)[number];
export type ReviewEvidenceScope = (typeof REVIEW_EVIDENCE_SCOPES)[number];
export type ReviewDecisionType = (typeof REVIEW_DECISIONS)[number];
export type ReviewReasonCode = (typeof REVIEW_REASON_CODES)[number];

export interface SubmitterDecisionSummary {
  decision: ReviewDecisionType;
  reason_code: ReviewReasonCode | null;
  reviewer_display_name: string | null;
  reviewer_note: string | null;
  proposed_text: string | null;
  decided_at: string;
  notes_redacted_at: string | null;
}

export interface SubmitterReviewView {
  review_id: string;
  submission_reason: ReviewSubmissionReason;
  status: ReviewStatus;
  language: Locale;
  evidence_scope: ReviewEvidenceScope;
  snapshot_id: string | null;
  evidence_schema_version: number;
  evidence_sha256: string;
  consent_granted_at: string;
  consent_withdrawn_at: string | null;
  evidence_purged_at: string | null;
  created_at: string;
  completed_at: string | null;
  cancelled_at: string | null;
  decision: SubmitterDecisionSummary | null;
}

export interface SubmitterReviewListResponse {
  items: SubmitterReviewView[];
  total: number;
  limit: number;
  offset: number;
}

export interface ReviewerQueueItemView {
  review_id: string;
  submission_reason: ReviewSubmissionReason;
  status: ReviewStatus;
  language: Locale;
  evidence_scope: ReviewEvidenceScope;
  evidence_schema_version: number;
  evidence_sha256: string;
  is_assigned_to_viewer: boolean;
  assigned_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export interface ReviewerQueueListResponse {
  items: ReviewerQueueItemView[];
  total: number;
  limit: number;
  offset: number;
}

export interface ReviewConventionsV1 {
  engine_version: string;
  ayanamsha: AyanamshaMode;
  house_system: "whole_sign";
  node_type: NodeType;
  year_days: number;
  ephemeris_source: ProvenanceDisplayStatus;
  time_certainty: ChatCertainty;
  lagna_boundary_sensitive: boolean;
}

export interface ReviewPlacementFactV1 {
  kind: "placement";
  fact_id: string;
  planet: ReviewPlanet;
  sign: ReviewZodiacSign;
  house: number;
  nakshatra: string;
  pada: 1 | 2 | 3 | 4;
  retrograde: boolean;
  certainty: ChatCertainty;
}

export interface ReviewDashaFactV1 {
  kind: "active_dasha";
  fact_id: string;
  method: "vimshottari-v1";
  level: "MD" | "AD" | "PD";
  lord: ReviewPlanet;
  parent_lord: ReviewPlanet | null;
  certainty: ChatCertainty;
}

export type ReviewFactV1 = ReviewPlacementFactV1 | ReviewDashaFactV1;

export interface ReviewSourceEvidenceV1 {
  citation_id: string;
  source_version: number;
  language: string;
  tier: 1 | 2 | 3;
  title: string;
  author: string | null;
  edition: string | null;
  chapter: string | null;
  page: string | null;
  verse: string | null;
  attribution: string;
  passage_text: string;
  content_sha256: string;
}

export interface ReviewClaimEvidenceV1 {
  kind: ChatClaimKind;
  target: ChatTarget;
  claim_text: string;
  rendered_answer: string;
  disclaimer: string;
  conditional: boolean;
  citation_id: string | null;
}

export interface ReviewEvidenceV1 {
  schema_version: 1;
  scope: ReviewEvidenceScope;
  language: Locale;
  conventions: ReviewConventionsV1 | null;
  facts: ReviewFactV1[];
  sources: ReviewSourceEvidenceV1[];
  claim: ReviewClaimEvidenceV1;
}

export interface ReviewerDecisionView {
  decision_id: string;
  decision: ReviewDecisionType;
  reason_code: ReviewReasonCode | null;
  reviewer_note: string | null;
  proposed_text: string | null;
  evidence_schema_version: number;
  evidence_sha256: string;
  decided_at: string;
  notes_redacted_at: string | null;
  decided_by_viewer: boolean;
}

export interface ReviewerReviewDetailView {
  review_id: string;
  submission_reason: ReviewSubmissionReason;
  status: ReviewStatus;
  language: Locale;
  evidence_scope: ReviewEvidenceScope;
  evidence_schema_version: number;
  evidence_sha256: string;
  evidence_available: boolean;
  evidence: ReviewEvidenceV1 | null;
  is_assigned_to_viewer: boolean;
  assigned_at: string | null;
  completed_at: string | null;
  consent_withdrawn_at: string | null;
  evidence_purged_at: string | null;
  created_at: string;
  decision: ReviewerDecisionView | null;
}

export interface ReviewSubmissionInput {
  consent_granted: boolean;
  sample_invitation?: string;
  submission_reason: ReviewSubmissionReason;
  language: Locale;
  snapshot_id: string | null;
  claim: ReviewableClaim;
}

export interface ReviewDecisionInput {
  decision: ReviewDecisionType;
  expected_evidence_sha256: string;
  reason_code?: ReviewReasonCode | null;
  reviewer_note?: string | null;
  proposed_text?: string | null;
}

export type ReviewIssue =
  | "session"
  | "forbidden"
  | "notFound"
  | "conflict"
  | "tooLarge"
  | "consentRequired"
  | "staleDigest"
  | "invalidEvidence"
  | "validation"
  | "network"
  | "unavailable";

export type DecisionValidationError =
  | "decisionRequired"
  | "reasonRequired"
  | "noteRequired"
  | "noteTooLong"
  | "proposedTooLong"
  | "proposedDisallowed"
  | "personalInfo"
  | "linksDisallowed";

export interface ScopedSessionAuth {
  getSnapshot: () => { isAuthenticated: boolean; user: { id: string } | null };
  getAccessToken: () => Promise<string | null>;
  onUnauthorizedRefresh: (failedToken?: string) => Promise<string | null>;
}

const UUID_RE = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;
const DIGEST_RE = /^[0-9a-f]{64}$/;
const CITATION_RE =
  /^[a-z0-9][a-z0-9-]{0,79}@[1-9]\d{0,9}\/[a-z0-9][a-z0-9-]{0,79}@[1-9]\d{0,9}$/;
const PLANETS = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"] as const;
const SIGNS = [
  "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
  "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces",
] as const;
const AYANAMSHAS = ["lahiri", "lahiri_1940", "raman", "krishnamurti"] as const;
const NODE_TYPES = ["mean", "true"] as const;
const EPHEMERIS_SOURCES = ["swieph", "moshier", "mixed", "unknown"] as const;
const YEAR_DAYS = [365.25, 360, 365.2425] as const;
const CLAIM_KINDS = [
  "chart_fact", "dasha_fact", "general_explanation", "interpretation", "conditional_interpretation",
] as const;

const EMAIL_RE = /[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/;
const ISO_DATE_RE = /\b(?:19|20)\d{2}-[01]\d-[0-3]\d\b/;
const COORDINATE_RE = /(?:[-+]?\d{1,2}\.\d{3,})\s*,\s*(?:[-+]?\d{1,3}\.\d{3,})/;
const LINK_OR_MARKUP_RE = /https?:\/\/|[<>]|\[[^\]]*\]\(/i;

const isRecord = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === "object" && !Array.isArray(value);

const member = <T>(value: unknown, values: readonly T[]): value is T =>
  values.some((entry) => entry === value);

function requireRecord(value: unknown, label: string): Record<string, unknown> {
  if (!isRecord(value)) throw new Error(`Invalid ${label}`);
  return value;
}

function requireString(value: unknown, label: string): string {
  if (typeof value !== "string") throw new Error(`Invalid ${label}`);
  return value;
}

function optionalString(value: unknown, label: string): string | null {
  if (value === null || value === undefined) return null;
  return requireString(value, label);
}

function requireUuid(value: unknown, label: string): string {
  const s = requireString(value, label);
  if (!UUID_RE.test(s)) throw new Error(`Invalid ${label} UUID`);
  return s;
}

function optionalUuid(value: unknown, label: string): string | null {
  if (value === null || value === undefined) return null;
  return requireUuid(value, label);
}

function requireDigest(value: unknown, label: string): string {
  const s = requireString(value, label);
  if (!DIGEST_RE.test(s)) throw new Error(`Invalid ${label} digest`);
  return s;
}

function requireTimestamp(value: unknown, label: string): string {
  const s = requireString(value, label);
  if (!Number.isFinite(Date.parse(s))) throw new Error(`Invalid ${label} timestamp`);
  return s;
}

function optionalTimestamp(value: unknown, label: string): string | null {
  if (value === null || value === undefined) return null;
  return requireTimestamp(value, label);
}

function requireInt(value: unknown, label: string, min = 0): number {
  if (typeof value !== "number" || !Number.isSafeInteger(value) || value < min) {
    throw new Error(`Invalid ${label}`);
  }
  return value;
}

function requireBool(value: unknown, label: string): boolean {
  if (typeof value !== "boolean") throw new Error(`Invalid ${label}`);
  return value;
}

function requireMember<T extends string | number>(
  value: unknown,
  allowed: readonly T[],
  label: string,
): T {
  if (!member(value, allowed)) throw new Error(`Invalid ${label}`);
  return value;
}

function parseSubmitterDecisionSummary(value: unknown): SubmitterDecisionSummary | null {
  if (value === null || value === undefined) return null;
  const obj = requireRecord(value, "submitter decision");
  return {
    decision: requireMember(obj.decision, REVIEW_DECISIONS, "decision"),
    reason_code: obj.reason_code == null
      ? null
      : requireMember(obj.reason_code, REVIEW_REASON_CODES, "reason_code"),
    reviewer_display_name: optionalString(obj.reviewer_display_name, "reviewer_display_name"),
    reviewer_note: optionalString(obj.reviewer_note, "reviewer_note"),
    proposed_text: optionalString(obj.proposed_text, "proposed_text"),
    decided_at: requireTimestamp(obj.decided_at, "decided_at"),
    notes_redacted_at: optionalTimestamp(obj.notes_redacted_at, "notes_redacted_at"),
  };
}

function parseSubmitterReviewView(value: unknown): SubmitterReviewView {
  const obj = requireRecord(value, "submitter review");
  return {
    review_id: requireUuid(obj.review_id, "review_id"),
    submission_reason: requireMember(obj.submission_reason, REVIEW_SUBMISSION_REASONS, "submission_reason"),
    status: requireMember(obj.status, REVIEW_STATUSES, "status"),
    language: requireMember(obj.language, ["en", "ne"] as const, "language"),
    evidence_scope: requireMember(obj.evidence_scope, REVIEW_EVIDENCE_SCOPES, "evidence_scope"),
    snapshot_id: optionalUuid(obj.snapshot_id, "snapshot_id"),
    evidence_schema_version: requireInt(obj.evidence_schema_version, "evidence_schema_version", 1),
    evidence_sha256: requireDigest(obj.evidence_sha256, "evidence_sha256"),
    consent_granted_at: requireTimestamp(obj.consent_granted_at, "consent_granted_at"),
    consent_withdrawn_at: optionalTimestamp(obj.consent_withdrawn_at, "consent_withdrawn_at"),
    evidence_purged_at: optionalTimestamp(obj.evidence_purged_at, "evidence_purged_at"),
    created_at: requireTimestamp(obj.created_at, "created_at"),
    completed_at: optionalTimestamp(obj.completed_at, "completed_at"),
    cancelled_at: optionalTimestamp(obj.cancelled_at, "cancelled_at"),
    decision: parseSubmitterDecisionSummary(obj.decision),
  };
}

function parseQueueItemView(value: unknown): ReviewerQueueItemView {
  const obj = requireRecord(value, "queue item");
  return {
    review_id: requireUuid(obj.review_id, "review_id"),
    submission_reason: requireMember(obj.submission_reason, REVIEW_SUBMISSION_REASONS, "submission_reason"),
    status: requireMember(obj.status, REVIEW_STATUSES, "status"),
    language: requireMember(obj.language, ["en", "ne"] as const, "language"),
    evidence_scope: requireMember(obj.evidence_scope, REVIEW_EVIDENCE_SCOPES, "evidence_scope"),
    evidence_schema_version: requireInt(obj.evidence_schema_version, "evidence_schema_version", 1),
    evidence_sha256: requireDigest(obj.evidence_sha256, "evidence_sha256"),
    is_assigned_to_viewer: requireBool(obj.is_assigned_to_viewer, "is_assigned_to_viewer"),
    assigned_at: optionalTimestamp(obj.assigned_at, "assigned_at"),
    completed_at: optionalTimestamp(obj.completed_at, "completed_at"),
    created_at: requireTimestamp(obj.created_at, "created_at"),
  };
}

function parseConventions(value: unknown): ReviewConventionsV1 | null {
  if (value === null || value === undefined) return null;
  const obj = requireRecord(value, "conventions");
  const yearDays = obj.year_days;
  if (typeof yearDays !== "number" || !YEAR_DAYS.some((y) => y === yearDays)) {
    throw new Error("Invalid year_days");
  }
  return {
    engine_version: requireString(obj.engine_version, "engine_version"),
    ayanamsha: requireMember(obj.ayanamsha, AYANAMSHAS, "ayanamsha"),
    house_system: requireMember(obj.house_system, ["whole_sign"] as const, "house_system"),
    node_type: requireMember(obj.node_type, NODE_TYPES, "node_type"),
    year_days: yearDays,
    ephemeris_source: requireMember(obj.ephemeris_source, EPHEMERIS_SOURCES, "ephemeris_source"),
    time_certainty: requireMember(obj.time_certainty, ["exact", "approximate"] as const, "time_certainty"),
    lagna_boundary_sensitive: requireBool(obj.lagna_boundary_sensitive, "lagna_boundary_sensitive"),
  };
}

function parseFact(value: unknown): ReviewFactV1 {
  const obj = requireRecord(value, "evidence fact");
  if (obj.kind === "placement") {
    const house = requireInt(obj.house, "fact.house", 1);
    if (house > 12) throw new Error("Invalid fact.house");
    const pada = requireInt(obj.pada, "fact.pada", 1);
    if (pada > 4) throw new Error("Invalid fact.pada");
    return {
      kind: "placement",
      fact_id: requireString(obj.fact_id, "fact.fact_id"),
      planet: requireMember(obj.planet, PLANETS, "fact.planet"),
      sign: requireMember(obj.sign, SIGNS, "fact.sign"),
      house,
      nakshatra: requireString(obj.nakshatra, "fact.nakshatra"),
      pada: pada as 1 | 2 | 3 | 4,
      retrograde: requireBool(obj.retrograde, "fact.retrograde"),
      certainty: requireMember(obj.certainty, ["exact", "approximate"] as const, "fact.certainty"),
    };
  }
  if (obj.kind === "active_dasha") {
    return {
      kind: "active_dasha",
      fact_id: requireString(obj.fact_id, "fact.fact_id"),
      method: requireMember(obj.method, ["vimshottari-v1"] as const, "fact.method"),
      level: requireMember(obj.level, ["MD", "AD", "PD"] as const, "fact.level"),
      lord: requireMember(obj.lord, PLANETS, "fact.lord"),
      parent_lord: obj.parent_lord == null ? null : requireMember(obj.parent_lord, PLANETS, "fact.parent_lord"),
      certainty: requireMember(obj.certainty, ["exact", "approximate"] as const, "fact.certainty"),
    };
  }
  throw new Error("Invalid evidence fact kind");
}

function parseSourceEvidence(value: unknown): ReviewSourceEvidenceV1 {
  const obj = requireRecord(value, "source evidence");
  const cid = requireString(obj.citation_id, "source.citation_id");
  if (!CITATION_RE.test(cid)) throw new Error("Invalid source.citation_id");
  return {
    citation_id: cid,
    source_version: requireInt(obj.source_version, "source.source_version", 1),
    language: requireString(obj.language, "source.language"),
    tier: requireMember(obj.tier, [1, 2, 3] as const, "source.tier"),
    title: requireString(obj.title, "source.title"),
    author: optionalString(obj.author, "source.author"),
    edition: optionalString(obj.edition, "source.edition"),
    chapter: optionalString(obj.chapter, "source.chapter"),
    page: optionalString(obj.page, "source.page"),
    verse: optionalString(obj.verse, "source.verse"),
    attribution: requireString(obj.attribution, "source.attribution"),
    passage_text: requireString(obj.passage_text, "source.passage_text"),
    content_sha256: requireDigest(obj.content_sha256, "source.content_sha256"),
  };
}

function parseClaimEvidence(value: unknown): ReviewClaimEvidenceV1 {
  const obj = requireRecord(value, "claim evidence");
  if (!isChatTarget(obj.target)) throw new Error("Invalid claim.target");
  const cid = optionalString(obj.citation_id, "claim.citation_id");
  if (cid !== null && !CITATION_RE.test(cid)) throw new Error("Invalid claim.citation_id");
  return {
    kind: requireMember(obj.kind, CLAIM_KINDS, "claim.kind"),
    target: obj.target,
    claim_text: requireString(obj.claim_text, "claim.claim_text"),
    rendered_answer: requireString(obj.rendered_answer, "claim.rendered_answer"),
    disclaimer: requireString(obj.disclaimer, "claim.disclaimer"),
    conditional: requireBool(obj.conditional, "claim.conditional"),
    citation_id: cid,
  };
}

function parseEvidence(value: unknown): ReviewEvidenceV1 | null {
  if (value === null || value === undefined) return null;
  const obj = requireRecord(value, "review evidence");
  if (obj.schema_version !== 1) throw new Error("Invalid evidence.schema_version");
  if (!Array.isArray(obj.facts) || obj.facts.length > 1) throw new Error("Invalid evidence.facts");
  if (!Array.isArray(obj.sources) || obj.sources.length > 1) throw new Error("Invalid evidence.sources");
  const scope = requireMember(obj.scope, REVIEW_EVIDENCE_SCOPES, "evidence.scope");
  const conventions = parseConventions(obj.conventions);
  const facts = obj.facts.map(parseFact);
  const sources = obj.sources.map(parseSourceEvidence);
  const claim = parseClaimEvidence(obj.claim);
  if (scope === "general" && (conventions !== null || facts.length > 0)) {
    throw new Error("Invalid general evidence invariants");
  }
  if (scope === "chart" && (conventions === null || facts.length !== 1)) {
    throw new Error("Invalid chart evidence invariants");
  }
  if (claim.citation_id === null ? sources.length !== 0 : sources.length !== 1 || sources[0].citation_id !== claim.citation_id) {
    throw new Error("Invalid source evidence invariants");
  }
  return {
    schema_version: 1,
    scope,
    language: requireMember(obj.language, ["en", "ne"] as const, "evidence.language"),
    conventions,
    facts,
    sources,
    claim,
  };
}

function parseReviewerDecisionView(value: unknown): ReviewerDecisionView | null {
  if (value === null || value === undefined) return null;
  const obj = requireRecord(value, "reviewer decision");
  return {
    decision_id: requireUuid(obj.decision_id, "decision_id"),
    decision: requireMember(obj.decision, REVIEW_DECISIONS, "decision"),
    reason_code: obj.reason_code == null
      ? null
      : requireMember(obj.reason_code, REVIEW_REASON_CODES, "reason_code"),
    reviewer_note: optionalString(obj.reviewer_note, "reviewer_note"),
    proposed_text: optionalString(obj.proposed_text, "proposed_text"),
    evidence_schema_version: requireInt(obj.evidence_schema_version, "evidence_schema_version", 1),
    evidence_sha256: requireDigest(obj.evidence_sha256, "evidence_sha256"),
    decided_at: requireTimestamp(obj.decided_at, "decided_at"),
    notes_redacted_at: optionalTimestamp(obj.notes_redacted_at, "notes_redacted_at"),
    decided_by_viewer: requireBool(obj.decided_by_viewer, "decided_by_viewer"),
  };
}

function parseReviewerDetailView(value: unknown): ReviewerReviewDetailView {
  const obj = requireRecord(value, "reviewer detail");
  return {
    review_id: requireUuid(obj.review_id, "review_id"),
    submission_reason: requireMember(obj.submission_reason, REVIEW_SUBMISSION_REASONS, "submission_reason"),
    status: requireMember(obj.status, REVIEW_STATUSES, "status"),
    language: requireMember(obj.language, ["en", "ne"] as const, "language"),
    evidence_scope: requireMember(obj.evidence_scope, REVIEW_EVIDENCE_SCOPES, "evidence_scope"),
    evidence_schema_version: requireInt(obj.evidence_schema_version, "evidence_schema_version", 1),
    evidence_sha256: requireDigest(obj.evidence_sha256, "evidence_sha256"),
    evidence_available: requireBool(obj.evidence_available, "evidence_available"),
    evidence: parseEvidence(obj.evidence),
    is_assigned_to_viewer: requireBool(obj.is_assigned_to_viewer, "is_assigned_to_viewer"),
    assigned_at: optionalTimestamp(obj.assigned_at, "assigned_at"),
    completed_at: optionalTimestamp(obj.completed_at, "completed_at"),
    consent_withdrawn_at: optionalTimestamp(obj.consent_withdrawn_at, "consent_withdrawn_at"),
    evidence_purged_at: optionalTimestamp(obj.evidence_purged_at, "evidence_purged_at"),
    created_at: requireTimestamp(obj.created_at, "created_at"),
    decision: parseReviewerDecisionView(obj.decision),
  };
}

function parsePaginated<T>(
  raw: unknown,
  limit: number,
  offset: number,
  parseItem: (item: unknown) => T,
): { items: T[]; total: number; limit: number; offset: number } {
  const obj = requireRecord(raw, "paginated response");
  if (!Array.isArray(obj.items)) throw new Error("Invalid paginated items");
  const total = requireInt(obj.total, "total", 0);
  const parsedLimit = requireInt(obj.limit, "limit", 1);
  const parsedOffset = requireInt(obj.offset, "offset", 0);
  if (parsedLimit !== limit || parsedOffset !== offset || obj.items.length > limit) {
    throw new Error("Mismatched pagination envelope");
  }
  return {
    items: obj.items.map(parseItem),
    total,
    limit: parsedLimit,
    offset: parsedOffset,
  };
}

function buildQueueQuery(
  basePath: string,
  params: { statuses?: readonly ReviewStatus[]; limit?: number; offset?: number } = {},
): { path: string; limit: number; offset: number } {
  const limit = Math.min(100, Math.max(1, params.limit ?? 20));
  const offset = Math.min(10000, Math.max(0, params.offset ?? 0));
  const search = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  if (params.statuses) {
    for (const status of params.statuses) {
      search.append("status", status);
    }
  }
  return { path: `${basePath}?${search.toString()}`, limit, offset };
}

export function createScopedAuthConfig(
  session: ScopedSessionAuth,
  expectedUserId: string,
  signal: AbortSignal,
  extra?: Pick<ApiClientConfig, "baseUrl" | "fetchImpl">,
): ApiClientConfig {
  const stillSameAccount = () => {
    if (signal.aborted) return false;
    const snap = session.getSnapshot();
    return snap.isAuthenticated && snap.user?.id === expectedUserId;
  };
  const scopedToken = async (resolve: () => Promise<string | null>) => {
    if (!stillSameAccount()) return null;
    const token = await resolve();
    return stillSameAccount() ? token : null;
  };
  return {
    ...extra,
    getAccessToken: () => scopedToken(session.getAccessToken),
    onUnauthorizedRefresh: (failed) => scopedToken(() => session.onUnauthorizedRefresh(failed)),
  };
}

export async function submitReview(
  config: ApiClientConfig,
  payload: ReviewSubmissionInput,
  signal?: AbortSignal,
): Promise<SubmitterReviewView> {
  const raw = await apiRequest<unknown>("/reviews", {
    method: "POST",
    body: {
      consent_granted: payload.consent_granted,
      sample_invitation: payload.sample_invitation,
      submission_reason: payload.submission_reason,
      language: payload.language,
      snapshot_id: payload.snapshot_id,
      claim: payload.claim,
    },
    config,
    signal,
  });
  return parseSubmitterReviewView(raw);
}

export async function listMyReviews(
  config: ApiClientConfig,
  params: { limit?: number; offset?: number } = {},
  signal?: AbortSignal,
): Promise<SubmitterReviewListResponse> {
  const { path, limit, offset } = buildQueueQuery("/reviews", params);
  const raw = await apiRequest<unknown>(path, { config, signal });
  return parsePaginated(raw, limit, offset, parseSubmitterReviewView);
}

export async function getMyReview(
  config: ApiClientConfig,
  reviewId: string,
  signal?: AbortSignal,
): Promise<SubmitterReviewView> {
  const raw = await apiRequest<unknown>(`/reviews/${requireUuid(reviewId, "review_id")}`, {
    config,
    signal,
  });
  return parseSubmitterReviewView(raw);
}

export async function cancelMyReview(
  config: ApiClientConfig,
  reviewId: string,
  signal?: AbortSignal,
): Promise<SubmitterReviewView> {
  const raw = await apiRequest<unknown>(`/reviews/${requireUuid(reviewId, "review_id")}/cancel`, {
    method: "POST",
    config,
    signal,
  });
  return parseSubmitterReviewView(raw);
}

export async function withdrawMyReviewConsent(
  config: ApiClientConfig,
  reviewId: string,
  signal?: AbortSignal,
): Promise<SubmitterReviewView> {
  const raw = await apiRequest<unknown>(
    `/reviews/${requireUuid(reviewId, "review_id")}/withdraw-consent`,
    { method: "POST", config, signal },
  );
  return parseSubmitterReviewView(raw);
}

export async function listReviewQueue(
  config: ApiClientConfig,
  params: { statuses?: readonly ReviewStatus[]; limit?: number; offset?: number } = {},
  signal?: AbortSignal,
): Promise<ReviewerQueueListResponse> {
  const { path, limit, offset } = buildQueueQuery("/review/queue", params);
  const raw = await apiRequest<unknown>(path, { config, signal });
  return parsePaginated(raw, limit, offset, parseQueueItemView);
}

export interface PractitionerStats {
  reviewed: number;
  verified: number;
  corrections: number;
  rejected: number;
  approval_rate_basis_points: number | null;
}

export async function readPractitionerStats(
  config: ApiClientConfig, signal: AbortSignal,
): Promise<PractitionerStats> {
  const raw = requireRecord(await apiRequest<unknown>("/review/stats", { config, signal }), "review statistics");
  const reviewed = requireInt(raw.reviewed, "reviewed count");
  const verified = requireInt(raw.verified, "verified count");
  const corrections = requireInt(raw.corrections, "correction count");
  const rejected = requireInt(raw.rejected, "rejected count");
  const rate = raw.approval_rate_basis_points === null
    ? null : requireInt(raw.approval_rate_basis_points, "verification rate");
  const expectedRate = reviewed === 0 ? null : Number(
    (BigInt(verified) * BigInt(10000) + BigInt(reviewed) / BigInt(2)) / BigInt(reviewed),
  );
  if (reviewed !== verified + corrections + rejected || rate !== expectedRate) {
    throw new Error("Inconsistent review statistics.");
  }
  return { reviewed, verified, corrections, rejected, approval_rate_basis_points: rate };
}

export async function getReviewerDetail(
  config: ApiClientConfig,
  reviewId: string,
  signal?: AbortSignal,
): Promise<ReviewerReviewDetailView> {
  const raw = await apiRequest<unknown>(`/review/${requireUuid(reviewId, "review_id")}`, {
    config,
    signal,
  });
  return parseReviewerDetailView(raw);
}

export async function claimReview(
  config: ApiClientConfig,
  reviewId: string,
  signal?: AbortSignal,
): Promise<ReviewerReviewDetailView> {
  const raw = await apiRequest<unknown>(`/review/${requireUuid(reviewId, "review_id")}/claim`, {
    method: "POST",
    config,
    signal,
  });
  return parseReviewerDetailView(raw);
}

export async function releaseReview(
  config: ApiClientConfig,
  reviewId: string,
  signal?: AbortSignal,
): Promise<ReviewerQueueItemView> {
  const raw = await apiRequest<unknown>(`/review/${requireUuid(reviewId, "review_id")}/release`, {
    method: "POST",
    config,
    signal,
  });
  return parseQueueItemView(raw);
}

export async function decideReview(
  config: ApiClientConfig,
  reviewId: string,
  payload: ReviewDecisionInput,
  signal?: AbortSignal,
): Promise<ReviewerReviewDetailView> {
  const raw = await apiRequest<unknown>(`/review/${requireUuid(reviewId, "review_id")}/decide`, {
    method: "POST",
    body: {
      decision: payload.decision,
      expected_evidence_sha256: payload.expected_evidence_sha256,
      reason_code: payload.reason_code ?? null,
      reviewer_note: payload.reviewer_note?.trim() ? payload.reviewer_note.trim() : null,
      proposed_text: payload.proposed_text?.trim() ? payload.proposed_text.trim() : null,
    },
    config,
    signal,
  });
  return parseReviewerDetailView(raw);
}

export async function listAdminReviews(
  config: ApiClientConfig,
  params: { statuses?: readonly ReviewStatus[]; limit?: number; offset?: number } = {},
  signal?: AbortSignal,
): Promise<ReviewerQueueListResponse> {
  const { path, limit, offset } = buildQueueQuery("/admin/reviews", params);
  const raw = await apiRequest<unknown>(path, { config, signal });
  return parsePaginated(raw, limit, offset, parseQueueItemView);
}

export async function getAdminReviewDetail(
  config: ApiClientConfig,
  reviewId: string,
  signal?: AbortSignal,
): Promise<ReviewerReviewDetailView> {
  const raw = await apiRequest<unknown>(
    `/admin/reviews/${requireUuid(reviewId, "review_id")}`,
    { config, signal },
  );
  return parseReviewerDetailView(raw);
}

export async function releaseAdminReview(
  config: ApiClientConfig,
  reviewId: string,
  signal?: AbortSignal,
): Promise<ReviewerQueueItemView> {
  const raw = await apiRequest<unknown>(
    `/admin/reviews/${requireUuid(reviewId, "review_id")}/release`,
    { method: "POST", config, signal },
  );
  return parseQueueItemView(raw);
}

export function validateDecisionInput(input: {
  decision: ReviewDecisionType | "";
  reason_code: ReviewReasonCode | "";
  reviewer_note: string;
  proposed_text: string;
}): DecisionValidationError | null {
  const note = input.reviewer_note.trim();
  const proposed = input.proposed_text.trim();
  if ([...note].length > MAX_REVIEWER_NOTE_CHARS) return "noteTooLong";
  if ([...proposed].length > MAX_PROPOSED_TEXT_CHARS) return "proposedTooLong";

  for (const field of [note, proposed]) {
    if (!field) continue;
    if (LINK_OR_MARKUP_RE.test(field)) return "linksDisallowed";
    if (EMAIL_RE.test(field) || ISO_DATE_RE.test(field) || COORDINATE_RE.test(field)) {
      return "personalInfo";
    }
  }
  if (!input.decision) return "decisionRequired";
  if (input.decision !== "correction_requested" && proposed.length > 0) {
    return "proposedDisallowed";
  }
  if (input.decision !== "verified") {
    if (!input.reason_code) return "reasonRequired";
    if (!note) return "noteRequired";
  }
  return null;
}

export function reviewIssue(error: unknown): ReviewIssue {
  if (!(error instanceof ApiClientError)) return "unavailable";
  if (error.status === 401) return "session";
  if (error.status === 403) return "forbidden";
  if (error.status === 404) return "notFound";
  if (error.status === 409) return "conflict";
  if (error.status === 413) return "tooLarge";
  if (error.status === 422) {
    if (error.responseCode === "consent_required") return "consentRequired";
    if (error.responseCode === "invalid_evidence") {
      return error.validationMessages.some((m) => m.includes("expected_evidence_sha256"))
        ? "staleDigest"
        : "invalidEvidence";
    }
    return "validation";
  }
  return error.code === "NETWORK_ERROR" ? "network" : "unavailable";
}
