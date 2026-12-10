import { ApiClientError, apiRequest, type ApiClientConfig } from "./client.ts";

export const MAX_MANIFEST_UPLOAD_BYTES = 2_000_000;
export const MAX_MANIFEST_UPLOAD_CHUNKS = 200;

export const RIGHTS_CLEARANCE_STATUSES = ["pending", "cleared", "rejected", "withdrawn"] as const;
export const EDITORIAL_STATUSES = ["pending", "approved", "rejected"] as const;
export const DISPLAY_APPROVAL_STATUSES = ["active", "revoked", "superseded"] as const;
export const SERVING_STATE_FILTERS = ["serving", "enabled_empty", "draft", "withdrawn"] as const;
export const KNOWLEDGE_TOPICS = [
  "planet_general",
  "sign_general",
  "house_general",
  "planet_in_house",
  "planet_in_sign",
  "nakshatra",
  "pada",
  "dasha",
] as const;

export type RightsClearanceStatus = (typeof RIGHTS_CLEARANCE_STATUSES)[number];
export type EditorialStatus = (typeof EDITORIAL_STATUSES)[number];
export type DisplayApprovalStatus = (typeof DISPLAY_APPROVAL_STATUSES)[number];
export type ServingStateFilter = (typeof SERVING_STATE_FILTERS)[number];
export type KnowledgeTopic = (typeof KNOWLEDGE_TOPICS)[number];

export type KnowledgeIssue =
  | "expired"
  | "forbidden"
  | "unavailable"
  | "not_found"
  | "no_usable_passages"
  | "conflict"
  | "too_large"
  | "digest_mismatch"
  | "test_collection_forbidden"
  | "too_many_chunks"
  | "validation"
  | "failed";

export interface PublicationReadinessSummary {
  rights_cleared: boolean;
  editorial_approved_count: number;
  editorial_pending_count: number;
  editorial_rejected_count: number;
  active_display_approval_count: number;
  retrieval_eligible_count: number;
  ready_on_publish_count: number;
  has_newer_published_version: boolean;
  active_predecessor_version: number | null;
  active_predecessor_approval_count: number;
  can_publish_lifecycle: boolean;
  can_publish_with_usable_passages: boolean;
  blockers: string[];
}

export interface KnowledgeSourceSummary {
  source_id: string;
  version: number;
  supersedes_version: number | null;
  tier: number;
  collection: "production" | "test";
  title: string;
  author: string;
  translator: string | null;
  edition: string;
  language: string;
  tradition: string;
  rights_status: string;
  rights_clearance_status: RightsClearanceStatus;
  enabled: boolean;
  published_at: string | null;
  withdrawn_at: string | null;
  chunk_count: number;
  editorial_approved_count: number;
  active_display_approval_count: number;
  retrieval_eligible_count: number;
  manifest_sha256: string;
}

export interface KnowledgeSourceListResponse {
  items: KnowledgeSourceSummary[];
  total: number;
  limit: number;
  offset: number;
}

export interface KnowledgeRightsRecord {
  status: string;
  basis: string | null;
  holder_or_custodian: string | null;
  evidence: string[];
  attribution: string | null;
  jurisdictions: string[];
  permitted_uses: string[];
  reviewed_on: string | null;
  review_reference: string | null;
}

export interface KnowledgeSourceDetail {
  source_id: string;
  version: number;
  supersedes_version: number | null;
  tier: number;
  collection: "production" | "test";
  title: string;
  author: string;
  translator: string | null;
  editor: string | null;
  edition: string;
  publisher: string;
  publication: string;
  language: string;
  tradition: string;
  source_url: string | null;
  artifact_url: string | null;
  archive_id: string | null;
  retrieved_on: string | null;
  artifact_format: string | null;
  selection: string | null;
  transcription: string | null;
  artifact_sha256: string;
  content_sha256: string;
  manifest_sha256: string;
  rights_status: string;
  rights: KnowledgeRightsRecord;
  rights_clearance_status: RightsClearanceStatus;
  rights_cleared_by: string | null;
  rights_cleared_at: string | null;
  rights_clearance_reference: string | null;
  enabled: boolean;
  publication_review: string | null;
  published_by: string | null;
  published_at: string | null;
  withdrawn_by: string | null;
  withdrawn_at: string | null;
  withdrawal_reason: string | null;
  chunk_count: number;
  readiness: PublicationReadinessSummary;
}

export interface DisplayApprovalRecord {
  id: string;
  citation_id: string;
  source_id: string;
  source_version: number;
  content_sha256: string;
  language: string;
  status: DisplayApprovalStatus;
  approved_by: string | null;
  approved_at: string;
  review_reference: string;
  explanation_review_reference: string | null;
  revoked_by: string | null;
  revoked_at: string | null;
  revocation_reason: string | null;
}

export interface DisplayApprovalListResponse {
  items: DisplayApprovalRecord[];
  total: number;
  limit: number;
  offset: number;
}

export interface KnowledgeChunkSummary {
  citation_id: string;
  source_id: string;
  source_version: number;
  chunk_key: string;
  revision: number;
  language: string;
  topic: string;
  tradition: string;
  locator: Record<string, unknown>;
  applicability: Record<string, unknown>;
  content_preview: string;
  content_sha256: string;
  editorial_status: EditorialStatus;
  editorial_review: string | null;
  editorial_reviewed_by: string | null;
  editorial_reviewed_at: string | null;
  has_active_display_approval: boolean;
  display_approval_status: DisplayApprovalStatus | null;
  retrieval_eligible: boolean;
  explanation_status: ExplanationReviewStatus;
  safety_passed: boolean;
}

export interface KnowledgeChunkListResponse {
  items: KnowledgeChunkSummary[];
  total: number;
  limit: number;
  offset: number;
}

export interface KnowledgeChunkDetail {
  citation_id: string;
  source_id: string;
  source_version: number;
  chunk_key: string;
  revision: number;
  language: string;
  topic: string;
  tradition: string;
  locator: Record<string, unknown>;
  applicability: Record<string, unknown>;
  content: string;
  content_sha256: string;
  editorial_status: EditorialStatus;
  editorial_review: string | null;
  editorial_reviewed_by: string | null;
  editorial_reviewed_at: string | null;
  safety_passed: boolean;
  active_display_approval: DisplayApprovalRecord | null;
  retrieval_eligible: boolean;
  explanation_status: ExplanationReviewStatus;
}

const EXPLANATION_REVIEW_STATUSES = ["ineligible", "pending", "reviewed"] as const;
type ExplanationReviewStatus = (typeof EXPLANATION_REVIEW_STATUSES)[number];

export interface ManifestChunkPreview {
  key: string;
  revision: number;
  citation_id: string;
  language: string;
  topic: string;
  content_sha256: string;
  safety_passed: boolean;
}

export interface ManifestValidationPreview {
  source_id: string;
  version: number;
  supersedes_version: number | null;
  tier: number;
  collection: "production" | "test";
  title: string;
  author: string;
  translator: string | null;
  edition: string;
  language: string;
  tradition: string;
  rights_status: string;
  rights: KnowledgeRightsRecord;
  manifest_sha256: string;
  content_sha256: string;
  artifact_sha256: string;
  chunk_count: number;
  identical_exists: boolean;
  conflict_reason: string | null;
  chunks: ManifestChunkPreview[];
}

export interface ManifestImportResponse {
  source_id: string;
  version: number;
  chunk_count: number;
  inserted: boolean;
  source: KnowledgeSourceDetail;
}

export interface KnowledgeWithdrawalResponse {
  source_id: string;
  version: number;
  rights_withdrawn: boolean;
  revoked_approval_count: number;
  purged_review_count: number;
  review_evidence_erased: boolean;
  source: KnowledgeSourceDetail;
}

const KEY_RE = /^[a-z0-9][a-z0-9-]{0,79}$/;
const SHA_RE = /^[0-9a-f]{64}$/;
const UUID_RE = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;

function asObj(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    throw new Error("Invalid knowledge payload");
  }
  return Object.fromEntries(Object.entries(value));
}

function asStr(value: unknown, field: string): string {
  if (typeof value !== "string") throw new Error(`Invalid knowledge string: ${field}`);
  return value;
}

function asOptStr(value: unknown, field: string): string | null {
  if (value === null || value === undefined) return null;
  return asStr(value, field);
}

function asInt(value: unknown, field: string): number {
  if (typeof value !== "number" || !Number.isSafeInteger(value) || value < 0) {
    throw new Error(`Invalid knowledge integer: ${field}`);
  }
  return value;
}

function asBool(value: unknown, field: string): boolean {
  if (typeof value !== "boolean") throw new Error(`Invalid knowledge boolean: ${field}`);
  return value;
}

function asEnum<T extends string>(values: readonly T[], value: unknown, field: string): T {
  const match = values.find((item) => item === value);
  if (!match) throw new Error(`Invalid knowledge enum: ${field}`);
  return match;
}

function asStringArray(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  return value.filter((item): item is string => typeof item === "string");
}

function asOptUuid(value: unknown, field: string): string | null {
  const raw = asOptStr(value, field);
  if (raw === null) return null;
  if (!UUID_RE.test(raw)) throw new Error(`Invalid UUID: ${field}`);
  return raw;
}

function requireKey(value: string, field: string): string {
  const trimmed = value.trim();
  if (!KEY_RE.test(trimmed)) throw new Error(`Invalid identifier: ${field}`);
  return trimmed;
}

function requireVersion(value: number): number {
  if (!Number.isSafeInteger(value) || value < 1) throw new Error("Invalid source version");
  return value;
}

function parseRightsRecord(value: unknown): KnowledgeRightsRecord {
  const obj = asObj(value);
  return {
    status: asStr(obj.status, "rights.status"),
    basis: asOptStr(obj.basis, "rights.basis"),
    holder_or_custodian: asOptStr(obj.holder_or_custodian, "rights.holder_or_custodian"),
    evidence: asStringArray(obj.evidence),
    attribution: asOptStr(obj.attribution, "rights.attribution"),
    jurisdictions: asStringArray(obj.jurisdictions),
    permitted_uses: asStringArray(obj.permitted_uses),
    reviewed_on: asOptStr(obj.reviewed_on, "rights.reviewed_on"),
    review_reference: asOptStr(obj.review_reference, "rights.review_reference"),
  };
}

function parseReadiness(value: unknown): PublicationReadinessSummary {
  const obj = asObj(value);
  const predVer = obj.active_predecessor_version;
  return {
    rights_cleared: asBool(obj.rights_cleared, "rights_cleared"),
    editorial_approved_count: asInt(obj.editorial_approved_count, "editorial_approved_count"),
    editorial_pending_count: asInt(obj.editorial_pending_count, "editorial_pending_count"),
    editorial_rejected_count: asInt(obj.editorial_rejected_count, "editorial_rejected_count"),
    active_display_approval_count: asInt(
      obj.active_display_approval_count,
      "active_display_approval_count",
    ),
    retrieval_eligible_count: asInt(obj.retrieval_eligible_count, "retrieval_eligible_count"),
    ready_on_publish_count: asInt(obj.ready_on_publish_count, "ready_on_publish_count"),
    has_newer_published_version: asBool(
      obj.has_newer_published_version,
      "has_newer_published_version",
    ),
    active_predecessor_version:
      predVer === null || predVer === undefined
        ? null
        : asInt(predVer, "active_predecessor_version"),
    active_predecessor_approval_count: asInt(
      obj.active_predecessor_approval_count,
      "active_predecessor_approval_count",
    ),
    can_publish_lifecycle: asBool(obj.can_publish_lifecycle, "can_publish_lifecycle"),
    can_publish_with_usable_passages: asBool(
      obj.can_publish_with_usable_passages,
      "can_publish_with_usable_passages",
    ),
    blockers: asStringArray(obj.blockers),
  };
}

function parseSourceSummary(value: unknown): KnowledgeSourceSummary {
  const obj = asObj(value);
  return {
    source_id: asStr(obj.source_id, "source_id"),
    version: asInt(obj.version, "version"),
    supersedes_version:
      obj.supersedes_version == null ? null : asInt(obj.supersedes_version, "supersedes_version"),
    tier: asInt(obj.tier, "tier"),
    collection: asEnum(["production", "test"] as const, obj.collection, "collection"),
    title: asStr(obj.title, "title"),
    author: asStr(obj.author, "author"),
    translator: asOptStr(obj.translator, "translator"),
    edition: asStr(obj.edition, "edition"),
    language: asStr(obj.language, "language"),
    tradition: asStr(obj.tradition, "tradition"),
    rights_status: asStr(obj.rights_status, "rights_status"),
    rights_clearance_status: asEnum(
      RIGHTS_CLEARANCE_STATUSES,
      obj.rights_clearance_status,
      "rights_clearance_status",
    ),
    enabled: asBool(obj.enabled, "enabled"),
    published_at: asOptStr(obj.published_at, "published_at"),
    withdrawn_at: asOptStr(obj.withdrawn_at, "withdrawn_at"),
    chunk_count: asInt(obj.chunk_count, "chunk_count"),
    editorial_approved_count: asInt(obj.editorial_approved_count, "editorial_approved_count"),
    active_display_approval_count: asInt(
      obj.active_display_approval_count,
      "active_display_approval_count",
    ),
    retrieval_eligible_count: asInt(obj.retrieval_eligible_count, "retrieval_eligible_count"),
    manifest_sha256: asStr(obj.manifest_sha256, "manifest_sha256"),
  };
}

export function parseSourceDetail(value: unknown): KnowledgeSourceDetail {
  const obj = asObj(value);
  return {
    source_id: asStr(obj.source_id, "source_id"),
    version: asInt(obj.version, "version"),
    supersedes_version:
      obj.supersedes_version == null ? null : asInt(obj.supersedes_version, "supersedes_version"),
    tier: asInt(obj.tier, "tier"),
    collection: asEnum(["production", "test"] as const, obj.collection, "collection"),
    title: asStr(obj.title, "title"),
    author: asStr(obj.author, "author"),
    translator: asOptStr(obj.translator, "translator"),
    editor: asOptStr(obj.editor, "editor"),
    edition: asStr(obj.edition, "edition"),
    publisher: asStr(obj.publisher, "publisher"),
    publication: asStr(obj.publication, "publication"),
    language: asStr(obj.language, "language"),
    tradition: asStr(obj.tradition, "tradition"),
    source_url: asOptStr(obj.source_url, "source_url"),
    artifact_url: asOptStr(obj.artifact_url, "artifact_url"),
    archive_id: asOptStr(obj.archive_id, "archive_id"),
    retrieved_on: asOptStr(obj.retrieved_on, "retrieved_on"),
    artifact_format: asOptStr(obj.artifact_format, "artifact_format"),
    selection: asOptStr(obj.selection, "selection"),
    transcription: asOptStr(obj.transcription, "transcription"),
    artifact_sha256: asStr(obj.artifact_sha256, "artifact_sha256"),
    content_sha256: asStr(obj.content_sha256, "content_sha256"),
    manifest_sha256: asStr(obj.manifest_sha256, "manifest_sha256"),
    rights_status: asStr(obj.rights_status, "rights_status"),
    rights: parseRightsRecord(obj.rights),
    rights_clearance_status: asEnum(
      RIGHTS_CLEARANCE_STATUSES,
      obj.rights_clearance_status,
      "rights_clearance_status",
    ),
    rights_cleared_by: asOptUuid(obj.rights_cleared_by, "rights_cleared_by"),
    rights_cleared_at: asOptStr(obj.rights_cleared_at, "rights_cleared_at"),
    rights_clearance_reference: asOptStr(
      obj.rights_clearance_reference,
      "rights_clearance_reference",
    ),
    enabled: asBool(obj.enabled, "enabled"),
    publication_review: asOptStr(obj.publication_review, "publication_review"),
    published_by: asOptUuid(obj.published_by, "published_by"),
    published_at: asOptStr(obj.published_at, "published_at"),
    withdrawn_by: asOptUuid(obj.withdrawn_by, "withdrawn_by"),
    withdrawn_at: asOptStr(obj.withdrawn_at, "withdrawn_at"),
    withdrawal_reason: asOptStr(obj.withdrawal_reason, "withdrawal_reason"),
    chunk_count: asInt(obj.chunk_count, "chunk_count"),
    readiness: parseReadiness(obj.readiness),
  };
}

export function parseDisplayApproval(value: unknown): DisplayApprovalRecord {
  const obj = asObj(value);
  const idStr = asStr(obj.id, "id");
  if (!UUID_RE.test(idStr)) throw new Error("Invalid display approval id");
  return {
    id: idStr,
    citation_id: asStr(obj.citation_id, "citation_id"),
    source_id: asStr(obj.source_id, "source_id"),
    source_version: asInt(obj.source_version, "source_version"),
    content_sha256: asStr(obj.content_sha256, "content_sha256"),
    language: asStr(obj.language, "language"),
    status: asEnum(DISPLAY_APPROVAL_STATUSES, obj.status, "status"),
    approved_by: asOptUuid(obj.approved_by, "approved_by"),
    approved_at: asStr(obj.approved_at, "approved_at"),
    review_reference: asStr(obj.review_reference, "review_reference"),
    explanation_review_reference: asOptStr(
      obj.explanation_review_reference,
      "explanation_review_reference",
    ),
    revoked_by: asOptUuid(obj.revoked_by, "revoked_by"),
    revoked_at: asOptStr(obj.revoked_at, "revoked_at"),
    revocation_reason: asOptStr(obj.revocation_reason, "revocation_reason"),
  };
}

function parseChunkSummary(value: unknown): KnowledgeChunkSummary {
  const obj = asObj(value);
  return {
    citation_id: asStr(obj.citation_id, "citation_id"),
    source_id: asStr(obj.source_id, "source_id"),
    source_version: asInt(obj.source_version, "source_version"),
    chunk_key: asStr(obj.chunk_key, "chunk_key"),
    revision: asInt(obj.revision, "revision"),
    language: asStr(obj.language, "language"),
    topic: asStr(obj.topic, "topic"),
    tradition: asStr(obj.tradition, "tradition"),
    locator: asObj(obj.locator),
    applicability: asObj(obj.applicability),
    content_preview: asStr(obj.content_preview, "content_preview"),
    content_sha256: asStr(obj.content_sha256, "content_sha256"),
    editorial_status: asEnum(EDITORIAL_STATUSES, obj.editorial_status, "editorial_status"),
    editorial_review: asOptStr(obj.editorial_review, "editorial_review"),
    editorial_reviewed_by: asOptUuid(obj.editorial_reviewed_by, "editorial_reviewed_by"),
    editorial_reviewed_at: asOptStr(obj.editorial_reviewed_at, "editorial_reviewed_at"),
    has_active_display_approval: asBool(
      obj.has_active_display_approval,
      "has_active_display_approval",
    ),
    display_approval_status:
      obj.display_approval_status == null
        ? null
        : asEnum(DISPLAY_APPROVAL_STATUSES, obj.display_approval_status, "display_approval_status"),
    retrieval_eligible: asBool(obj.retrieval_eligible, "retrieval_eligible"),
    explanation_status: asEnum(
      EXPLANATION_REVIEW_STATUSES,
      obj.explanation_status,
      "explanation_status",
    ),
    safety_passed: asBool(obj.safety_passed, "safety_passed"),
  };
}

export function parseChunkDetail(value: unknown): KnowledgeChunkDetail {
  const obj = asObj(value);
  return {
    citation_id: asStr(obj.citation_id, "citation_id"),
    source_id: asStr(obj.source_id, "source_id"),
    source_version: asInt(obj.source_version, "source_version"),
    chunk_key: asStr(obj.chunk_key, "chunk_key"),
    revision: asInt(obj.revision, "revision"),
    language: asStr(obj.language, "language"),
    topic: asStr(obj.topic, "topic"),
    tradition: asStr(obj.tradition, "tradition"),
    locator: asObj(obj.locator),
    applicability: asObj(obj.applicability),
    content: asStr(obj.content, "content"),
    content_sha256: asStr(obj.content_sha256, "content_sha256"),
    editorial_status: asEnum(EDITORIAL_STATUSES, obj.editorial_status, "editorial_status"),
    editorial_review: asOptStr(obj.editorial_review, "editorial_review"),
    editorial_reviewed_by: asOptUuid(obj.editorial_reviewed_by, "editorial_reviewed_by"),
    editorial_reviewed_at: asOptStr(obj.editorial_reviewed_at, "editorial_reviewed_at"),
    safety_passed: asBool(obj.safety_passed, "safety_passed"),
    active_display_approval:
      obj.active_display_approval == null
        ? null
        : parseDisplayApproval(obj.active_display_approval),
    retrieval_eligible: asBool(obj.retrieval_eligible, "retrieval_eligible"),
    explanation_status: asEnum(
      EXPLANATION_REVIEW_STATUSES,
      obj.explanation_status,
      "explanation_status",
    ),
  };
}

function parseManifestPreview(value: unknown): ManifestValidationPreview {
  const obj = asObj(value);
  if (!Array.isArray(obj.chunks)) throw new Error("Invalid manifest preview chunks");
  return {
    source_id: asStr(obj.source_id, "source_id"),
    version: asInt(obj.version, "version"),
    supersedes_version:
      obj.supersedes_version == null ? null : asInt(obj.supersedes_version, "supersedes_version"),
    tier: asInt(obj.tier, "tier"),
    collection: asEnum(["production", "test"] as const, obj.collection, "collection"),
    title: asStr(obj.title, "title"),
    author: asStr(obj.author, "author"),
    translator: asOptStr(obj.translator, "translator"),
    edition: asStr(obj.edition, "edition"),
    language: asStr(obj.language, "language"),
    tradition: asStr(obj.tradition, "tradition"),
    rights_status: asStr(obj.rights_status, "rights_status"),
    rights: parseRightsRecord(obj.rights),
    manifest_sha256: asStr(obj.manifest_sha256, "manifest_sha256"),
    content_sha256: asStr(obj.content_sha256, "content_sha256"),
    artifact_sha256: asStr(obj.artifact_sha256, "artifact_sha256"),
    chunk_count: asInt(obj.chunk_count, "chunk_count"),
    identical_exists: asBool(obj.identical_exists, "identical_exists"),
    conflict_reason: asOptStr(obj.conflict_reason, "conflict_reason"),
    chunks: obj.chunks.map((entry) => {
      const c = asObj(entry);
      return {
        key: asStr(c.key, "chunk.key"),
        revision: asInt(c.revision, "chunk.revision"),
        citation_id: asStr(c.citation_id, "chunk.citation_id"),
        language: asStr(c.language, "chunk.language"),
        topic: asStr(c.topic, "chunk.topic"),
        content_sha256: asStr(c.content_sha256, "chunk.content_sha256"),
        safety_passed: asBool(c.safety_passed, "chunk.safety_passed"),
      };
    }),
  };
}

function parsePage<T>(
  raw: unknown,
  limit: number,
  offset: number,
  mapper: (entry: unknown) => T,
): { items: T[]; total: number; limit: number; offset: number } {
  const obj = asObj(raw);
  if (!Array.isArray(obj.items)) throw new Error("Invalid knowledge page items");
  const total = asInt(obj.total, "total");
  const respLimit = asInt(obj.limit, "limit");
  const respOffset = asInt(obj.offset, "offset");
  if (respLimit !== limit || respOffset !== offset || obj.items.length > limit) {
    throw new Error("Mismatched knowledge pagination");
  }
  return { items: obj.items.map(mapper), total, limit: respLimit, offset: respOffset };
}

export async function listKnowledgeSources(
  config: ApiClientConfig,
  params: {
    q?: string;
    rights_clearance_status?: RightsClearanceStatus | "";
    serving_state?: ServingStateFilter | "";
    tier?: 2 | 3 | "";
    limit?: number;
    offset?: number;
  } = {},
  signal?: AbortSignal,
): Promise<KnowledgeSourceListResponse> {
  const limit = params.limit ?? 20;
  const offset = params.offset ?? 0;
  const qs = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  if (params.q && params.q.trim()) qs.set("q", params.q.trim());
  if (params.rights_clearance_status) {
    qs.set("rights_clearance_status", params.rights_clearance_status);
  }
  if (params.serving_state) qs.set("serving_state", params.serving_state);
  if (params.tier === 2 || params.tier === 3) qs.set("tier", String(params.tier));
  const raw = await apiRequest<unknown>(`/admin/knowledge/sources?${qs}`, { config, signal });
  return parsePage(raw, limit, offset, parseSourceSummary);
}

export async function getKnowledgeSourceDetail(
  config: ApiClientConfig,
  sourceId: string,
  version: number,
  signal?: AbortSignal,
): Promise<KnowledgeSourceDetail> {
  const raw = await apiRequest<unknown>(
    `/admin/knowledge/sources/${requireKey(sourceId, "source_id")}/${requireVersion(version)}`,
    { config, signal },
  );
  return parseSourceDetail(raw);
}

export async function listKnowledgeSourceChunks(
  config: ApiClientConfig,
  sourceId: string,
  version: number,
  params: {
    editorial_status?: EditorialStatus | "";
    display_approved?: boolean | "";
    topic?: KnowledgeTopic | "";
    q?: string;
    limit?: number;
    offset?: number;
  } = {},
  signal?: AbortSignal,
): Promise<KnowledgeChunkListResponse> {
  const limit = params.limit ?? 20;
  const offset = params.offset ?? 0;
  const qs = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  if (params.editorial_status) qs.set("editorial_status", params.editorial_status);
  if (params.display_approved !== "" && params.display_approved !== undefined) {
    qs.set("display_approved", String(params.display_approved));
  }
  if (params.topic) qs.set("topic", params.topic);
  if (params.q && params.q.trim()) qs.set("q", params.q.trim());
  const raw = await apiRequest<unknown>(
    `/admin/knowledge/sources/${requireKey(sourceId, "source_id")}/${requireVersion(version)}/chunks?${qs}`,
    { config, signal },
  );
  return parsePage(raw, limit, offset, parseChunkSummary);
}

export async function getKnowledgeChunkDetail(
  config: ApiClientConfig,
  sourceId: string,
  version: number,
  chunkKey: string,
  signal?: AbortSignal,
): Promise<KnowledgeChunkDetail> {
  const raw = await apiRequest<unknown>(
    `/admin/knowledge/sources/${requireKey(sourceId, "source_id")}/${requireVersion(version)}/chunks/${requireKey(chunkKey, "chunk_key")}`,
    { config, signal },
  );
  return parseChunkDetail(raw);
}

export async function listKnowledgeDisplayApprovals(
  config: ApiClientConfig,
  sourceId: string,
  version: number,
  params: {
    status?: DisplayApprovalStatus | "";
    limit?: number;
    offset?: number;
  } = {},
  signal?: AbortSignal,
): Promise<DisplayApprovalListResponse> {
  const limit = params.limit ?? 20;
  const offset = params.offset ?? 0;
  const qs = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  if (params.status) qs.set("status", params.status);
  const raw = await apiRequest<unknown>(
    `/admin/knowledge/sources/${requireKey(sourceId, "source_id")}/${requireVersion(version)}/approvals?${qs}`,
    { config, signal },
  );
  return parsePage(raw, limit, offset, parseDisplayApproval);
}

export async function validateKnowledgeManifest(
  config: ApiClientConfig,
  manifestJson: string,
  signal?: AbortSignal,
): Promise<ManifestValidationPreview> {
  const raw = await apiRequest<unknown>("/admin/knowledge/manifests/validate", {
    method: "POST",
    body: { manifest_json: manifestJson },
    config,
    signal,
  });
  return parseManifestPreview(raw);
}

export async function importKnowledgeManifest(
  config: ApiClientConfig,
  payload: { manifest_json: string; expected_manifest_sha256: string },
  signal?: AbortSignal,
): Promise<ManifestImportResponse> {
  if (!SHA_RE.test(payload.expected_manifest_sha256)) {
    throw new Error("Invalid expected manifest SHA-256");
  }
  const raw = await apiRequest<unknown>("/admin/knowledge/manifests/import", {
    method: "POST",
    body: payload,
    config,
    signal,
  });
  const obj = asObj(raw);
  return {
    source_id: asStr(obj.source_id, "source_id"),
    version: asInt(obj.version, "version"),
    chunk_count: asInt(obj.chunk_count, "chunk_count"),
    inserted: asBool(obj.inserted, "inserted"),
    source: parseSourceDetail(obj.source),
  };
}

export async function clearSourceRights(
  config: ApiClientConfig,
  sourceId: string,
  version: number,
  payload: { review_reference: string; expected_manifest_sha256: string },
  signal?: AbortSignal,
): Promise<KnowledgeSourceDetail> {
  const raw = await apiRequest<unknown>(
    `/admin/knowledge/sources/${requireKey(sourceId, "source_id")}/${requireVersion(version)}/rights/clear`,
    { method: "POST", body: payload, config, signal },
  );
  return parseSourceDetail(raw);
}

export async function rejectSourceRights(
  config: ApiClientConfig,
  sourceId: string,
  version: number,
  payload: { reason: string; expected_manifest_sha256: string },
  signal?: AbortSignal,
): Promise<KnowledgeSourceDetail> {
  const raw = await apiRequest<unknown>(
    `/admin/knowledge/sources/${requireKey(sourceId, "source_id")}/${requireVersion(version)}/rights/reject`,
    { method: "POST", body: payload, config, signal },
  );
  return parseSourceDetail(raw);
}

export async function approveChunkEditorial(
  config: ApiClientConfig,
  sourceId: string,
  version: number,
  chunkKey: string,
  payload: {
    citation_id: string;
    expected_content_sha256: string;
    review_reference: string;
  },
  signal?: AbortSignal,
): Promise<KnowledgeChunkDetail> {
  const raw = await apiRequest<unknown>(
    `/admin/knowledge/sources/${requireKey(sourceId, "source_id")}/${requireVersion(version)}/chunks/${requireKey(chunkKey, "chunk_key")}/editorial/approve`,
    { method: "POST", body: payload, config, signal },
  );
  return parseChunkDetail(raw);
}

export async function rejectChunkEditorial(
  config: ApiClientConfig,
  sourceId: string,
  version: number,
  chunkKey: string,
  payload: {
    citation_id: string;
    expected_content_sha256: string;
    reason: string;
  },
  signal?: AbortSignal,
): Promise<KnowledgeChunkDetail> {
  const raw = await apiRequest<unknown>(
    `/admin/knowledge/sources/${requireKey(sourceId, "source_id")}/${requireVersion(version)}/chunks/${requireKey(chunkKey, "chunk_key")}/editorial/reject`,
    { method: "POST", body: payload, config, signal },
  );
  return parseChunkDetail(raw);
}

export async function approvePassageDisplay(
  config: ApiClientConfig,
  sourceId: string,
  version: number,
  chunkKey: string,
  payload: {
    citation_id: string;
    expected_content_sha256: string;
    expected_language: string;
    expected_source_version: number;
    review_reference: string;
  },
  signal?: AbortSignal,
): Promise<DisplayApprovalRecord> {
  const raw = await apiRequest<unknown>(
    `/admin/knowledge/sources/${requireKey(sourceId, "source_id")}/${requireVersion(version)}/chunks/${requireKey(chunkKey, "chunk_key")}/display/approve`,
    { method: "POST", body: payload, config, signal },
  );
  return parseDisplayApproval(raw);
}

export async function reviewPassageExplanation(
  config: ApiClientConfig,
  chunk: KnowledgeChunkDetail,
  approvalId: string,
  decision: "attest" | "remove",
  reviewReference: string,
  signal: AbortSignal,
): Promise<DisplayApprovalRecord> {
  const sourceId = requireKey(chunk.source_id, "source_id");
  const version = requireVersion(chunk.source_version);
  const chunkKey = requireKey(chunk.chunk_key, "chunk_key");
  const raw = await apiRequest<unknown>(
    `/admin/knowledge/sources/${sourceId}/${version}/chunks/${chunkKey}/explanation/review`,
    {
      method: "POST",
      body: {
        citation_id: chunk.citation_id,
        expected_approval_id: approvalId,
        expected_content_sha256: chunk.content_sha256,
        expected_language: chunk.language,
        expected_source_version: version,
        expected_applicability: chunk.applicability,
        decision,
        confirmed: true,
        review_reference: reviewReference,
      },
      config,
      signal,
    },
  );
  return parseDisplayApproval(raw);
}

export async function revokePassageDisplay(
  config: ApiClientConfig,
  sourceId: string,
  version: number,
  chunkKey: string,
  payload: { citation_id: string; reason: string },
  signal?: AbortSignal,
): Promise<DisplayApprovalRecord> {
  const raw = await apiRequest<unknown>(
    `/admin/knowledge/sources/${requireKey(sourceId, "source_id")}/${requireVersion(version)}/chunks/${requireKey(chunkKey, "chunk_key")}/display/revoke`,
    { method: "POST", body: payload, config, signal },
  );
  return parseDisplayApproval(raw);
}

export async function publishSourceRelease(
  config: ApiClientConfig,
  sourceId: string,
  version: number,
  payload: {
    publication_review: string;
    expected_manifest_sha256: string;
  },
  signal?: AbortSignal,
): Promise<KnowledgeSourceDetail> {
  const raw = await apiRequest<unknown>(
    `/admin/knowledge/sources/${requireKey(sourceId, "source_id")}/${requireVersion(version)}/publish`,
    { method: "POST", body: payload, config, signal },
  );
  return parseSourceDetail(raw);
}

export async function withdrawSourceRelease(
  config: ApiClientConfig,
  sourceId: string,
  version: number,
  payload: {
    reason: string;
    rights_withdrawn: boolean;
    expected_manifest_sha256: string;
  },
  signal?: AbortSignal,
): Promise<KnowledgeWithdrawalResponse> {
  const raw = await apiRequest<unknown>(
    `/admin/knowledge/sources/${requireKey(sourceId, "source_id")}/${requireVersion(version)}/withdraw`,
    { method: "POST", body: payload, config, signal },
  );
  const obj = asObj(raw);
  return {
    source_id: asStr(obj.source_id, "source_id"),
    version: asInt(obj.version, "version"),
    rights_withdrawn: asBool(obj.rights_withdrawn, "rights_withdrawn"),
    revoked_approval_count: asInt(obj.revoked_approval_count, "revoked_approval_count"),
    purged_review_count: asInt(obj.purged_review_count, "purged_review_count"),
    review_evidence_erased: asBool(obj.review_evidence_erased, "review_evidence_erased"),
    source: parseSourceDetail(obj.source),
  };
}

export function knowledgeIssue(error: unknown): KnowledgeIssue {
  if (!(error instanceof ApiClientError)) return "failed";
  if (error.status === 401) return "expired";
  if (error.status === 403) return "forbidden";
  if (error.status === 503) return "unavailable";
  if (error.status === 404) return "not_found";
  if (error.status === 413) return "too_large";
  if (error.status === 409) {
    return error.responseCode === "no_usable_passages" ? "no_usable_passages" : "conflict";
  }
  if (error.status === 422) {
    if (error.responseCode === "digest_mismatch") return "digest_mismatch";
    if (error.responseCode === "test_collection_forbidden") return "test_collection_forbidden";
    if (error.responseCode === "too_many_chunks") return "too_many_chunks";
    return "validation";
  }
  return "failed";
}
