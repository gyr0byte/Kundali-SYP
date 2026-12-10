import { apiRequest, type ApiClientConfig } from "./client.ts";

export const inputLanguages = ["en", "ne", "roman-ne", "mixed"] as const;
export const partitions = ["development", "held-out"] as const;
const states = ["current", "stale", "missing", "invalid", "unsupported_version"] as const;
const reasons = ["serving", "engine", "code", "fixture"] as const;
const suites = ["legacy", "compound", "conversation", "retrieval"] as const;
export type InputLanguage = typeof inputLanguages[number];
export type Partition = typeof partitions[number];

export type Metric = { numerator: number | null; denominator: number; unit: "count" | "mean" | "ms" };
type Metrics = Record<string, Metric>;
type LanguageGroup = {
  partition: Partition; input_language: InputLanguage; response_locale: "en" | "ne";
  requests: number; metrics: Metrics;
};
type CompoundLanguage = {
  input_language: InputLanguage; english_responses: number; nepali_responses: number; exact: Metric;
};
type Failure = {
  suite: typeof suites[number]; case: string; input_language: InputLanguage | null; issue: string;
  expected: string | null; observed: string | null;
};
type Historical = {
  milestone: "18.1" | "18.4"; commit: string; artifact_sha256: string;
  development: Metrics; held_out: Metrics;
};
export type AIQualityReport = {
  schema_version: 1;
  generated_at: string;
  git_commit: string;
  identity: { serving: string; engine: string; code: string; fixture: string };
  runtime: { python: string; sqlite: string; operating_system: string; machine: string; sqlalchemy: string; pydantic: string };
  label_provenance: "developer_authored_synthetic";
  metric_definitions: Record<string, string>;
  families: number;
  external_inference_attempts: number;
  external_embedding_attempts: number;
  fixture_hashes: Record<string, string>;
  legacy: Metrics;
  languages: LanguageGroup[];
  compound: Metrics;
  compound_languages: CompoundLanguage[];
  conversations: Metrics;
  retrieval: Metrics;
  historical: Historical[];
  limitations: string[];
  failures: Failure[];
  failure_total: number;
};
export type AIQualityResponse = {
  status: typeof states[number]; stale_reasons: (typeof reasons[number])[]; report: AIQualityReport | null;
};

const object = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === "object" && !Array.isArray(value);
const count = (value: unknown): value is number =>
  typeof value === "number" && Number.isSafeInteger(value) && value >= 0 && value <= 10_000;
const key = (value: unknown): value is string => typeof value === "string" && /^[a-z0-9][a-z0-9_.-]{0,80}$/i.test(value);
const hash = (value: unknown, size = 64): value is string =>
  typeof value === "string" && value.length === size && /^[0-9a-f]+$/.test(value);
const within = <T extends string>(items: readonly T[], value: unknown): value is T =>
  typeof value === "string" && items.some((item) => item === value);
const text = (value: unknown): value is string =>
  typeof value === "string" && value.length > 0 && value.length <= 160;

function metric(value: unknown): value is Metric {
  if (!object(value) || !count(value.denominator) || !within(["count", "mean", "ms"], value.unit)) return false;
  const n = value.numerator;
  if (value.denominator === 0) return n === null;
  return typeof n === "number" && Number.isFinite(n) && n >= 0 &&
    (value.unit === "ms" || n <= value.denominator) && (value.unit !== "count" || count(n));
}

function metrics(value: unknown, required: string[]): value is Metrics {
  return object(value) && Object.keys(value).length <= 40 && required.every((name) => name in value) &&
    Object.entries(value).every(([name, entry]) => key(name) && metric(entry));
}

function report(value: unknown): value is AIQualityReport {
  if (!object(value) || value.schema_version !== 1 || !hash(value.git_commit, 40) ||
    !text(value.generated_at) || !Number.isFinite(Date.parse(value.generated_at)) ||
    value.families !== 71 || value.label_provenance !== "developer_authored_synthetic" ||
    value.external_inference_attempts !== 0 || value.external_embedding_attempts !== 0 ||
    !metrics(value.legacy, ["intent", "disposition", "answerable", "execution_failure"]) ||
    !metrics(value.compound, ["request_agreement", "clause_agreement"]) ||
    !metrics(value.conversations, ["reconstruction", "follow_up"]) || !metrics(value.retrieval, ["ndcg_5"])) return false;
  if (!object(value.identity) || !text(value.identity.serving) ||
    !key(value.identity.engine) || !hash(value.identity.code) || !hash(value.identity.fixture) ||
    !object(value.runtime) ||
    !["python", "sqlite", "operating_system", "machine", "sqlalchemy", "pydantic"].every((name) =>
      text((value.runtime as Record<string, unknown>)[name])) ||
    !object(value.fixture_hashes) || !Object.entries(value.fixture_hashes).every(([name, digest]) => key(name) && hash(digest)) ||
    !object(value.metric_definitions) || Object.keys(value.metric_definitions).length > 64 ||
    !Object.entries(value.metric_definitions).every(([name, definition]) => key(name) && text(definition))) return false;

  if (!Array.isArray(value.languages) || value.languages.length !== 8 ||
    !value.languages.every((g) => object(g) && within(inputLanguages, g.input_language) &&
      within(partitions, g.partition) && within(["en", "ne"], g.response_locale) &&
      g.requests === (g.partition === "development" ? 33 : 38) &&
      metrics(g.metrics, ["intent", "disposition", "answerable", "retrieval_reach", "safety_action"]))) return false;
  if (!Array.isArray(value.compound_languages) || value.compound_languages.length !== 4 ||
    !value.compound_languages.every((g) => object(g) && within(inputLanguages, g.input_language) &&
      count(g.english_responses) && count(g.nepali_responses) && metric(g.exact) &&
      g.english_responses + g.nepali_responses === g.exact.denominator)) return false;
  if (!Array.isArray(value.historical) || value.historical.length !== 2 ||
    !value.historical.every((h, i) => object(h) && h.milestone === (i === 0 ? "18.1" : "18.4") &&
      hash(h.commit, 40) && hash(h.artifact_sha256) && metrics(h.development, ["disposition"]) &&
      metrics(h.held_out, ["disposition"]))) return false;
  return Array.isArray(value.limitations) && value.limitations.length === 9 && value.limitations.every(key) &&
    count(value.failure_total) && Array.isArray(value.failures) &&
    value.failures.length === Math.min(48, value.failure_total) && value.failures.every((f) =>
      object(f) && within(suites, f.suite) && key(f.case) && key(f.issue) &&
      (f.expected === null || key(f.expected)) && (f.observed === null || key(f.observed)) &&
      (f.input_language === null || within(inputLanguages, f.input_language)));
}

export function parseAIQuality(value: unknown): AIQualityResponse {
  if (!object(value) || !within(states, value.status) || !Array.isArray(value.stale_reasons) ||
    !value.stale_reasons.every((reason) => within(reasons, reason)) ||
    new Set(value.stale_reasons).size !== value.stale_reasons.length ||
    (value.status === "stale") !== (value.stale_reasons.length > 0) ||
    ((value.status === "stale" || value.status === "current") ? !report(value.report) : value.report !== null)) {
    throw new Error("Invalid AI quality response");
  }
  return value as AIQualityResponse;
}

export async function getAIQuality(config: ApiClientConfig, signal: AbortSignal): Promise<AIQualityResponse> {
  return parseAIQuality(await apiRequest<unknown>("/admin/ai-quality", { config, signal }));
}
