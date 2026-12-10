import { apiRequest, type ApiClientConfig } from "./client.ts";

export const qualityModules = ["civil", "ephemeris", "houses", "lunar", "dasha", "uncertainty",
  "divisional_dignity", "transits", "milan", "panchang"] as const;
export const evidenceClasses = ["mathematical", "same_engine", "independent", "regression"] as const;
export const outcomeStates = ["passed", "failed", "inconclusive", "not_comparable", "missing_reference",
  "not_run", "unqualified"] as const;
const units = ["degrees", "degrees_per_day", "seconds", "days", "julian_days", "category"] as const;
const details = ["within_tolerance", "exceeded_tolerance", "classification_mismatch", "boundary_overlap",
  "uncertain_birth_time", "different_convention", "unsupported", "engine_error", "reference_missing",
  "milan_pending", "panchang_pending"] as const;
const freshnessKeys = ["engine", "native", "binding", "timezone", "calendar", "code", "fixture", "ephemeris", "flags"] as const;
const conditions = ["current", "stale", "missing", "invalid", "unsupported_version"] as const;

export type QualityModule = typeof qualityModules[number];
export type EvidenceClass = typeof evidenceClasses[number];
export type Outcome = typeof outcomeStates[number];
export type Unit = typeof units[number];
export type Detail = typeof details[number];
export type Freshness = typeof freshnessKeys[number];
export type Condition = typeof conditions[number];
export type Counts = Record<Outcome, number>;

export interface QualityObservation {
  case_id: string;
  module: QualityModule;
  metric: string;
  reference: string;
  evidence: EvidenceClass;
  convention: string;
  unit: Unit;
  status: Outcome;
  detail: Detail;
  actual: number | string | null;
  expected: number | string | null;
  tolerance: number | null;
  error: number | null;
  source: "swieph" | "moshier" | "mixed" | null;
}

export interface QualitySummary {
  module: QualityModule;
  evidence: EvidenceClass;
  metric: string;
  unit: Unit;
  tolerance: number | null;
  counts: Counts;
  comparable: number;
  mean_error: number | null;
  median_error: number | null;
  max_error: number | null;
  exceeded: number;
}

interface QualityReference {
  id: string;
  title: string;
  category: EvidenceClass;
  version: string;
  method: string;
  limitations: string;
  url: string | null;
  retrieved_on: string | null;
  artifact_sha256: string | null;
}

interface QualityCase {
  id: string;
  classification: "synthetic" | "public_reference";
  input: { date: string; time: string; timezone: string; latitude: number; longitude: number } | null;
  parameters: string[];
  digest: string;
}

interface Environment {
  engine: string; native: string; binding: string; tzdata: string; calendar: string;
  native_sha256: string; code_sha256: string; fixture_sha256: string; calendar_sha256: string;
  requested_flags: string;
  ephemeris_files: { name: string; sha256: string }[];
}

export interface QualityReport {
  schema_version: 1;
  generated_at: string;
  git_commit: string | null;
  evidence_sha256: string;
  evidence: {
    environment: Environment;
    fixture_version: 1;
    references: QualityReference[];
    cases: QualityCase[];
    observations: QualityObservation[];
    summaries: QualitySummary[];
  };
}

export type QualityResponse =
  | { status: "current" | "stale"; report: QualityReport; stale_reasons: Freshness[] }
  | { status: "missing" | "invalid" | "unsupported_version"; report: null; stale_reasons: [] };

const sources = ["swieph", "moshier", "mixed"] as const;
const keyPattern = /^[a-z0-9][a-z0-9_-]{0,63}$/;
const shaPattern = /^[a-f0-9]{64}$/;
const record = (value: unknown): value is Record<string, unknown> => !!value && typeof value === "object" && !Array.isArray(value);
const member = (values: readonly string[], candidate: unknown): boolean => typeof candidate === "string" && values.includes(candidate);
const label = (value: unknown): value is string => typeof value === "string" && value.length > 0 && value.length <= 220;
const pattern = (value: unknown, regex: RegExp) => typeof value === "string" && regex.test(value);
const dateTime = (value: unknown) => typeof value === "string" &&
  /(?:Z|[+-]\d{2}:\d{2})$/.test(value) && Number.isFinite(Date.parse(value));
const number = (value: unknown): value is number => typeof value === "number" && Number.isFinite(value) && Math.abs(value) <= 1e10;
const count = (value: unknown): value is number => number(value) && Number.isInteger(value) && value >= 0 && value <= 1400;
const metricNumber = (value: unknown) => value === null || (number(value) && value >= 0);
const value = (input: unknown) => input === null || number(input) || label(input);

function all(value: unknown, limit: number, check: (item: unknown) => boolean): value is unknown[] {
  return Array.isArray(value) && value.length <= limit && value.every(check);
}

function reference(row: unknown) {
  return record(row) && pattern(row.id, keyPattern) && member(evidenceClasses, row.category) &&
    [row.title, row.version, row.method, row.limitations].every(label) &&
    (row.url === null || pattern(row.url, /^https:\/\/[a-zA-Z0-9./_?=%&+:#@-]{1,692}$/)) &&
    (row.retrieved_on === null || pattern(row.retrieved_on, /^\d{4}-\d{2}-\d{2}$/)) &&
    (row.artifact_sha256 === null || pattern(row.artifact_sha256, shaPattern));
}

function fixture(row: unknown) {
  return record(row) && pattern(row.id, keyPattern) && pattern(row.digest, shaPattern) &&
    member(["synthetic", "public_reference"], row.classification) && all(row.parameters, 5, label) &&
    (row.input === null || (record(row.input) && label(row.input.date) && label(row.input.time) &&
      label(row.input.timezone) && number(row.input.latitude) && number(row.input.longitude)));
}

function observation(row: unknown) {
  return record(row) && pattern(row.case_id, keyPattern) && pattern(row.metric, keyPattern) &&
    pattern(row.reference, keyPattern) && member(qualityModules, row.module) && member(evidenceClasses, row.evidence) &&
    member(units, row.unit) && member(outcomeStates, row.status) && member(details, row.detail) && label(row.convention) &&
    value(row.expected) && value(row.actual) && metricNumber(row.error) && metricNumber(row.tolerance) &&
    (row.source === null || member(sources, row.source));
}

function summary(row: unknown) {
  if (!record(row) || !pattern(row.metric, keyPattern) || !member(qualityModules, row.module) ||
    !member(evidenceClasses, row.evidence) || !member(units, row.unit) || !record(row.counts) ||
    !count(row.comparable) || !count(row.exceeded) ||
    ![row.tolerance, row.mean_error, row.median_error, row.max_error].every(metricNumber)) return false;
  const counts = row.counts as Record<string, unknown>;
  return outcomeStates.every((state) => count(counts[state])) && row.exceeded <= row.comparable &&
    row.comparable === Number(counts.passed) + Number(counts.failed) &&
    (row.comparable > 0 || [row.mean_error, row.median_error, row.max_error].every((metric) => metric === null));
}

function environment(row: unknown) {
  return record(row) && [row.engine, row.native, row.binding, row.tzdata, row.calendar, row.requested_flags].every(label) &&
    [row.native_sha256, row.code_sha256, row.fixture_sha256, row.calendar_sha256].every((hash) => pattern(hash, shaPattern)) &&
    all(row.ephemeris_files, 64, (file) => record(file) && pattern(file.name, /^[a-zA-Z0-9_-]{1,40}\.se1$/) && pattern(file.sha256, shaPattern));
}

function report(row: unknown) {
  if (!record(row) || row.schema_version !== 1 || !dateTime(row.generated_at) || !pattern(row.evidence_sha256, shaPattern) ||
      (row.git_commit !== null && !pattern(row.git_commit, /^[a-f0-9]{40}$/)) || !record(row.evidence)) return false;
  const { evidence } = row;
  if (evidence.fixture_version !== 1 || !environment(evidence.environment) || !all(evidence.references, 25, reference) ||
      !all(evidence.cases, 120, fixture) || !all(evidence.observations, 1400, observation) ||
      !all(evidence.summaries, 300, summary)) return false;
  const ids = new Set((evidence.cases as QualityCase[]).map((item) => item.id));
  const references = new Map((evidence.references as QualityReference[]).map((item) => [item.id, item.category]));
  return ids.size === evidence.cases.length && references.size === evidence.references.length &&
    (evidence.observations as QualityObservation[]).every((row) => ids.has(row.case_id) && references.get(row.reference) === row.evidence);
}

export function parseCalculationQuality(value: unknown): QualityResponse {
  if (!record(value) || !member(conditions, value.status) || !all(value.stale_reasons, 9, (reason) => member(freshnessKeys, reason))) {
    throw new Error("Invalid calculation quality response");
  }
  const active = value.status === "current" || value.status === "stale";
  if ((value.status === "stale") !== (value.stale_reasons.length > 0) || (active ? !report(value.report) : value.report !== null)) {
    throw new Error("Invalid calculation quality report");
  }
  return value as unknown as QualityResponse;
}

export async function getCalculationQuality(config: ApiClientConfig, signal: AbortSignal) {
  const result = await apiRequest<unknown>("/admin/calculation-quality", { config, signal });
  return parseCalculationQuality(result);
}
