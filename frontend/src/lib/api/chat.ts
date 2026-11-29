import type { Locale, TimeCertainty } from "../kundali/types.ts";
import { ApiClientError, apiRequest, type ApiClientConfig } from "./client.ts";

export const CHAT_QUESTION_LIMIT = 300;
const outcomes = [
  "answered", "snapshot_required", "uncertain_birth_time", "dasha_unavailable",
  "unsupported_request", "insufficient_knowledge", "grounding_failed", "restricted_request",
  "crisis_support", "provider_failure", "provider_timeout",
] as const;
const kinds = ["chart_fact", "dasha_fact", "general_explanation", "interpretation",
  "conditional_interpretation"] as const;
const planets = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"] as const;
const signs = ["Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo", "Libra", "Scorpio",
  "Sagittarius", "Capricorn", "Aquarius", "Pisces"] as const;
type Planet = typeof planets[number];
type Sign = typeof signs[number];
export type ChatOutcome = typeof outcomes[number];
type ChatTarget =
  | { topic: "planet_general"; planet: Planet }
  | { topic: "sign_general"; sign: Sign }
  | { topic: "house_general"; house: number }
  | { topic: "planet_in_house"; planet: Planet; house: number }
  | { topic: "planet_in_sign"; planet: Planet; sign: Sign }
  | { topic: "nakshatra"; body: Planet; nakshatra: string }
  | { topic: "pada"; body: Planet; nakshatra: string; pada: number }
  | { topic: "dasha"; method: "vimshottari-v1"; level: "MD" | "AD" | "PD"; lord: Planet; parent_lord: Planet | null };

export interface ChatCitation {
  citation_id: string;
  source_version: number;
  language: string;
  tier: 1 | 2 | 3;
  title: string;
  attribution: string;
  author: string | null;
  edition: string | null;
  chapter: string | null;
  page: string | null;
  verse: string | null;
}

interface ChatClaim {
  kind: typeof kinds[number];
  target: ChatTarget;
  text: string;
  conditional: boolean;
  citation_id: string | null;
}

export interface ChatResponse {
  language: Locale;
  outcome: ChatOutcome;
  answer: string;
  claims: readonly ChatClaim[];
  citations: readonly ChatCitation[];
  disclaimer: string | null;
  snapshot: { snapshot_id: string; is_current_profile_revision: boolean; time_certainty: TimeCertainty } | null;
  evaluated_at: string | null;
}

export interface ChatRequest {
  question: string;
  language: Locale;
  snapshot_id?: string;
}

const isRecord = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === "object" && !Array.isArray(value);
const member = <T>(value: unknown, values: readonly T[]) => values.some((item) => item === value);
const bounded = (value: unknown, limit: number) =>
  typeof value === "string" && value.trim().length > 0 && value.length <= limit;
const integer = (value: unknown, limit: number) =>
  typeof value === "number" && Number.isInteger(value) && value >= 1 && value <= limit;
const citationId = (value: unknown) =>
  typeof value === "string" && /^[a-z0-9][a-z0-9-]{0,79}@[1-9]\d{0,9}\/[a-z0-9][a-z0-9-]{0,79}@[1-9]\d{0,9}$/.test(value);

function isTarget(value: unknown): boolean {
  if (!isRecord(value)) return false;
  switch (value.topic) {
    case "planet_general": return member(value.planet, planets);
    case "sign_general": return member(value.sign, signs);
    case "house_general": return integer(value.house, 12);
    case "planet_in_house": return member(value.planet, planets) && integer(value.house, 12);
    case "planet_in_sign": return member(value.planet, planets) && member(value.sign, signs);
    case "nakshatra":
    case "pada": return member(value.body, planets) && bounded(value.nakshatra, 250) &&
      (value.topic === "nakshatra" || integer(value.pada, 4));
    case "dasha": return value.method === "vimshottari-v1" && member(value.level, ["MD", "AD", "PD"]) &&
      member(value.lord, planets) && (value.parent_lord === null || member(value.parent_lord, planets));
    default: return false;
  }
}

function isCitation(value: unknown): value is ChatCitation {
  return isRecord(value) && citationId(value.citation_id) && integer(value.source_version, 2147483647) &&
    integer(value.tier, 3) && bounded(value.language, 35) && bounded(value.title, 250) &&
    bounded(value.attribution, 250) && ["author", "edition", "chapter", "page", "verse"]
      .every((key) => value[key] === null || bounded(value[key], 250));
}

function isResponse(value: unknown, request: ChatRequest): value is ChatResponse {
  if (!isRecord(value) || value.language !== request.language || !member(value.outcome, outcomes) ||
    !bounded(value.answer, 2000) || (value.disclaimer !== null && !bounded(value.disclaimer, 400)) ||
    !Array.isArray(value.claims) || !Array.isArray(value.citations) || value.citations.length > 1 ||
    !value.citations.every(isCitation)) return false;
  if (value.snapshot !== null && (!isRecord(value.snapshot) || !request.snapshot_id ||
    value.snapshot.snapshot_id !== request.snapshot_id ||
    typeof value.snapshot.is_current_profile_revision !== "boolean" ||
    !member(value.snapshot.time_certainty, ["exact", "approximate", "unknown"]))) return false;
  if (value.evaluated_at !== null && (typeof value.evaluated_at !== "string" ||
    value.evaluated_at.length > 40 || !/(?:Z|[+-]\d\d:\d\d)$/.test(value.evaluated_at) ||
    !Number.isFinite(Date.parse(value.evaluated_at)))) return false;
  if (value.outcome !== "answered") return value.claims.length === 0 && value.citations.length === 0;
  const claim: unknown = value.claims[0];
  if (value.claims.length !== 1 || !isRecord(claim) || !member(claim.kind, kinds) ||
    !isTarget(claim.target) || !bounded(claim.text, 400) || typeof claim.conditional !== "boolean") return false;
  const knowledge = claim.kind === "general_explanation" || claim.kind === "interpretation" ||
    claim.kind === "conditional_interpretation";
  return knowledge
    ? citationId(claim.citation_id) && value.citations[0]?.citation_id === claim.citation_id
    : claim.citation_id === null && value.citations.length === 0;
}

export async function askGroundedChat(config: ApiClientConfig, request: ChatRequest, signal: AbortSignal) {
  const response = await apiRequest<unknown>("/chat", { method: "POST", body: request, config, signal });
  if (!isResponse(response, request)) throw new Error("Invalid grounded chat response");
  return response;
}

export function chatIssue(error: unknown) {
  if (!(error instanceof ApiClientError)) return "unavailable";
  switch (error.status) {
    case 401: return "session";
    case 403: return "forbidden";
    case 404: return "missing";
    case 413:
    case 422: return "invalid";
    case 429: return "rateLimit";
    default: return error.code === "NETWORK_ERROR" ? "network" : "unavailable";
  }
}
