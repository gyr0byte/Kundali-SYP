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
export type ChatOutcome = (typeof outcomes)[number];
export type ChatClaimKind = (typeof kinds)[number];
export type ChatCertainty = "exact" | "approximate";
export type GeneralChatTarget =
  | { topic: "planet_general"; planet: Planet }
  | { topic: "sign_general"; sign: Sign }
  | { topic: "house_general"; house: number };
export type PlacementChatTarget =
  | { topic: "planet_in_house"; planet: Planet; house: number }
  | { topic: "planet_in_sign"; planet: Planet; sign: Sign }
  | { topic: "nakshatra"; body: Planet; nakshatra: string }
  | { topic: "pada"; body: Planet; nakshatra: string; pada: number };
export type DashaChatTarget = {
  topic: "dasha";
  method: "vimshottari-v1";
  level: "MD" | "AD" | "PD";
  lord: Planet;
  parent_lord: Planet | null;
};
export type ChatTarget = GeneralChatTarget | PlacementChatTarget | DashaChatTarget;

export interface ReviewablePlacementClaim {
  kind: "chart_fact";
  fact_id: string;
  target: PlacementChatTarget;
  certainty: ChatCertainty;
}

export interface ReviewableActiveDashaClaim {
  kind: "dasha_fact";
  fact_id: string;
  target: DashaChatTarget;
  period_id: string;
  evaluated_at: string;
  certainty: ChatCertainty;
}

export interface ReviewableGeneralExplanationClaim {
  kind: "general_explanation";
  target: GeneralChatTarget;
  citation_id: string;
}

export interface ReviewableInterpretationClaim {
  kind: "interpretation" | "conditional_interpretation";
  basis: ReviewablePlacementClaim | ReviewableActiveDashaClaim;
  citation_id: string;
}

export type ReviewableClaim =
  | ReviewablePlacementClaim
  | ReviewableActiveDashaClaim
  | ReviewableGeneralExplanationClaim
  | ReviewableInterpretationClaim;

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
  approved_passage?: string | null;
  claims: readonly ChatClaim[];
  citations: readonly ChatCitation[];
  disclaimer: string | null;
  snapshot: { snapshot_id: string; is_current_profile_revision: boolean; time_certainty: TimeCertainty } | null;
  evaluated_at: string | null;
  reviewable_claim?: ReviewableClaim | null;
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
const citationId = (value: unknown): value is string =>
  typeof value === "string" && /^[a-z0-9][a-z0-9-]{0,79}@[1-9]\d{0,9}\/[a-z0-9][a-z0-9-]{0,79}@[1-9]\d{0,9}$/.test(value);
const referenceId = (value: unknown): value is string =>
  typeof value === "string" && value.length >= 1 && value.length <= 256 && /^[A-Za-z0-9_:+.-]+$/.test(value);
const isoInstant = (value: unknown): value is string =>
  typeof value === "string" && value.length <= 40 && /(?:Z|[+-]\d\d:\d\d)$/.test(value) &&
  Number.isFinite(Date.parse(value));

export function isGeneralChatTarget(value: unknown): value is GeneralChatTarget {
  if (!isRecord(value)) return false;
  switch (value.topic) {
    case "planet_general": return member(value.planet, planets);
    case "sign_general": return member(value.sign, signs);
    case "house_general": return integer(value.house, 12);
    default: return false;
  }
}

export function isPlacementChatTarget(value: unknown): value is PlacementChatTarget {
  if (!isRecord(value)) return false;
  switch (value.topic) {
    case "planet_in_house": return member(value.planet, planets) && integer(value.house, 12);
    case "planet_in_sign": return member(value.planet, planets) && member(value.sign, signs);
    case "nakshatra":
    case "pada": return member(value.body, planets) && bounded(value.nakshatra, 250) &&
      (value.topic === "nakshatra" || integer(value.pada, 4));
    default: return false;
  }
}

export function isDashaChatTarget(value: unknown): value is DashaChatTarget {
  return isRecord(value) && value.topic === "dasha" && value.method === "vimshottari-v1" &&
    member(value.level, ["MD", "AD", "PD"]) && member(value.lord, planets) &&
    (value.parent_lord === null || member(value.parent_lord, planets));
}

export function isChatTarget(value: unknown): value is ChatTarget {
  return isGeneralChatTarget(value) || isPlacementChatTarget(value) || isDashaChatTarget(value);
}

function isFactClaim(value: unknown): value is ReviewablePlacementClaim | ReviewableActiveDashaClaim {
  if (!isRecord(value) || !member(value.certainty, ["exact", "approximate"]) || !referenceId(value.fact_id)) {
    return false;
  }
  if (value.kind === "chart_fact") return isPlacementChatTarget(value.target);
  if (value.kind === "dasha_fact") {
    return isDashaChatTarget(value.target) && referenceId(value.period_id) && isoInstant(value.evaluated_at);
  }
  return false;
}

export function isReviewableClaim(value: unknown): value is ReviewableClaim {
  if (!isRecord(value)) return false;
  if (value.kind === "chart_fact" || value.kind === "dasha_fact") return isFactClaim(value);
  if (value.kind === "general_explanation") {
    return isGeneralChatTarget(value.target) && citationId(value.citation_id);
  }
  if (value.kind === "interpretation" || value.kind === "conditional_interpretation") {
    return isFactClaim(value.basis) && citationId(value.citation_id);
  }
  return false;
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
  if (value.evaluated_at !== null && !isoInstant(value.evaluated_at)) return false;
  const hasPassage = value.approved_passage !== undefined && value.approved_passage !== null;
  if (hasPassage && !bounded(value.approved_passage, 1200)) return false;
  if (value.outcome !== "answered") {
    return !hasPassage && value.claims.length === 0 && value.citations.length === 0 &&
      (value.reviewable_claim === undefined || value.reviewable_claim === null);
  }
  const claim: unknown = value.claims[0];
  if (value.claims.length !== 1 || !isRecord(claim) || !member(claim.kind, kinds) ||
    !isChatTarget(claim.target) || !bounded(claim.text, 400) || typeof claim.conditional !== "boolean") return false;
  if (value.reviewable_claim !== undefined && value.reviewable_claim !== null) {
    if (!isReviewableClaim(value.reviewable_claim) || value.reviewable_claim.kind !== claim.kind) return false;
  }
  const knowledge = claim.kind === "general_explanation" || claim.kind === "interpretation" ||
    claim.kind === "conditional_interpretation";
  return knowledge
    ? citationId(claim.citation_id) && value.citations[0]?.citation_id === claim.citation_id
    : !hasPassage && claim.citation_id === null && value.citations.length === 0;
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
