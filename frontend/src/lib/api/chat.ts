import type { DignityKind, Locale, TimeCertainty } from "../kundali/types.ts";
import { NAKSHATRA_NE } from "../kundali/constants.ts";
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
  | { topic: "planet_general"; planet: Planet; association?: "colour" }
  | { topic: "sign_general"; sign: Sign }
  | { topic: "house_general"; house: number };
export type PlacementChatTarget =
  | { topic: "planet_in_house"; planet: Planet; house: number }
  | { topic: "planet_in_sign"; planet: Planet; sign: Sign; dignity?: DignityKind }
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

interface Qualification {
  generation?: "generated" | "fallback" | "personalized";
  explanation?: string | null;
  caveat?: string | null;
}

export interface ChatResponse extends Qualification {
  calculation?: "get_house_details" | "get_divisional_placement" | "get_dasha_timeline" | "get_transit_details";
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
  context_token?: string;
  question: string;
  language: Locale;
  snapshot_id?: string;
}

const unavailableReasons = [
  "unsupported_request", "insufficient_knowledge", "uncertain_birth_time", "snapshot_required", "dasha_unavailable",
] as const;
export type UnavailableChatReason = typeof unavailableReasons[number];

export interface SupportedChatPart {
  id: string;
  disposition: "supported";
  claim: ChatClaim;
  citation: (ChatCitation & { applicability: ChatTarget; content_sha256: string }) | null;
  approved_passage: string | null;
  snapshot: ChatResponse["snapshot"];
  evaluated_at: string | null;
  reviewable_claim: ReviewableClaim;
}

export interface UnavailableChatPart {
  id: string;
  disposition: "unavailable";
  reason: UnavailableChatReason;
  message: string;
}

interface ChartOverview {
  topic: { kind: string; house: number | null; planet: string | null };
  snapshot: NonNullable<ChatResponse["snapshot"]>;
  evaluated_at: string | null;
  title: string;
  lines: readonly string[];
  method: string;
  limitation: string;
}

export interface MultipartChatResponse extends Qualification {
  overview?: ChartOverview;
  explanations?: readonly { part_id: string; explanation: string; caveat: string }[];
  format: "parts-v1";
  language: Locale;
  outcome: "answered" | "partial" | "unavailable" | "fallback";
  parts: readonly (SupportedChatPart | UnavailableChatPart)[];
  fallback_code: Exclude<ChatOutcome, "answered"> | null;
  message: string | null;
  disclaimer: string | null;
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
    case "planet_general": return member(value.planet, planets) &&
      (!Object.hasOwn(value, "association") || value.association === "colour");
    case "sign_general": return member(value.sign, signs);
    case "house_general": return integer(value.house, 12);
    default: return false;
  }
}

export function isPlacementChatTarget(value: unknown): value is PlacementChatTarget {
  if (!isRecord(value)) return false;
  switch (value.topic) {
    case "planet_in_house": return member(value.planet, planets) && integer(value.house, 12);
    case "planet_in_sign": return member(value.planet, planets) && member(value.sign, signs) &&
      (!Object.hasOwn(value, "dignity") || (!member(value.planet, ["Rahu", "Ketu"]) &&
        member(value.dignity, ["exalted", "debilitated", "moolatrikona", "own_sign", "friend", "neutral", "enemy"])));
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
  if (!isRecord(value) || "generation" in value || "explanation" in value || "caveat" in value ||
    value.language !== request.language || !member(value.outcome, outcomes) ||
    !bounded(value.answer, 2000) || (value.disclaimer !== null && !bounded(value.disclaimer, 400)) ||
    !Array.isArray(value.claims) || !Array.isArray(value.citations) || value.citations.length > 1 ||
    !value.citations.every(isCitation)) return false;
  if (value.snapshot !== null && (!isRecord(value.snapshot) || !request.snapshot_id ||
    value.snapshot.snapshot_id !== request.snapshot_id ||
    typeof value.snapshot.is_current_profile_revision !== "boolean" ||
    !member(value.snapshot.time_certainty, ["exact", "approximate", "unknown"]))) return false;
  if (value.evaluated_at !== null && !isoInstant(value.evaluated_at)) return false;
  if ("calculation" in value) {
    const timed = value.calculation === "get_dasha_timeline" || value.calculation === "get_transit_details";
    return hasFields(value, ["calculation", "language", "outcome", "answer", "disclaimer", "snapshot",
      "evaluated_at", "claims", "citations", "approved_passage", "reviewable_claim"]) &&
      member(value.calculation, ["get_house_details", "get_divisional_placement",
        "get_dasha_timeline", "get_transit_details"]) && value.outcome === "answered" &&
      isRecord(value.snapshot) && value.snapshot.is_current_profile_revision === true &&
      value.snapshot.time_certainty !== "unknown" && timed === (value.evaluated_at !== null) &&
      bounded(value.answer, 400) && bounded(value.disclaimer, 400) && value.claims.length === 0 &&
      value.citations.length === 0 && value.approved_passage === null && value.reviewable_claim === null;
  }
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
    const review = value.reviewable_claim;
    if (!isReviewableClaim(review) || review.kind !== claim.kind ||
      !sameTarget("basis" in review ? review.basis.target : review.target, claim.target) ||
      ("citation_id" in review && review.citation_id !== claim.citation_id)) return false;
  }
  const knowledge = claim.kind === "general_explanation" || claim.kind === "interpretation" ||
    claim.kind === "conditional_interpretation";
  if (claim.kind === "general_explanation") {
    if (!isGeneralChatTarget(claim.target) || value.snapshot !== null || claim.conditional) return false;
  } else {
    if (!isRecord(value.snapshot) || value.snapshot.time_certainty === "unknown" ||
      claim.conditional !== (value.snapshot.time_certainty === "approximate")) return false;
    if (claim.kind === "chart_fact" && !isPlacementChatTarget(claim.target)) return false;
    if (claim.kind === "dasha_fact" && !isDashaChatTarget(claim.target)) return false;
    if (claim.kind === "interpretation" && claim.conditional) return false;
    if (claim.kind === "conditional_interpretation" && !claim.conditional) return false;
  }
  if ((claim.target.topic === "dasha") !== (value.evaluated_at !== null)) return false;
  return knowledge
    ? hasPassage && citationId(claim.citation_id) && value.citations[0]?.citation_id === claim.citation_id
    : !hasPassage && claim.citation_id === null && value.citations.length === 0;
}

const hasFields = (value: Record<string, unknown>, keys: readonly string[]) =>
  Object.keys(value).length === keys.length && keys.every((key) => Object.hasOwn(value, key));

function sameTarget(target: ChatTarget, other: ChatTarget) {
  const otherFields = Object.entries(other);
  return Object.keys(target).length === otherFields.length &&
    otherFields.every(([key, value]) => Object.getOwnPropertyDescriptor(target, key)?.value === value);
}

function applicableCitation(rule: ChatTarget, target: ChatTarget) {
  return sameTarget(rule, target) || (rule.topic === "dasha" && target.topic === "dasha" &&
    rule.parent_lord === null && sameTarget(rule, { ...target, parent_lord: null }));
}

function isKnownTarget(value: unknown): value is ChatTarget {
  if (!isChatTarget(value)) return false;
  switch (value.topic) {
    case "planet_general": return hasFields(value, value.association === "colour"
      ? ["topic", "planet", "association"] : ["topic", "planet"]);
    case "sign_general": return hasFields(value, ["topic", "sign"]);
    case "house_general": return hasFields(value, ["topic", "house"]);
    case "planet_in_house": return hasFields(value, ["topic", "planet", "house"]);
    case "planet_in_sign": return hasFields(value, value.dignity
      ? ["topic", "planet", "sign", "dignity"] : ["topic", "planet", "sign"]);
    case "nakshatra": return Object.hasOwn(NAKSHATRA_NE, value.nakshatra) && hasFields(value, ["topic", "body", "nakshatra"]);
    case "pada": return Object.hasOwn(NAKSHATRA_NE, value.nakshatra) && hasFields(value, ["topic", "body", "nakshatra", "pada"]);
    case "dasha": return hasFields(value, ["topic", "method", "level", "lord", "parent_lord"]) &&
      (value.parent_lord === null || value.level !== "MD");
  }
}

function isBoundReview(value: unknown): value is ReviewableClaim {
  if (!isRecord(value) || !isReviewableClaim(value)) return false;
  switch (value.kind) {
    case "chart_fact": return hasFields(value, ["kind", "fact_id", "target", "certainty"]);
    case "dasha_fact": return hasFields(value, ["kind", "fact_id", "target", "certainty", "period_id", "evaluated_at"]);
    case "general_explanation": return hasFields(value, ["kind", "target", "citation_id"]);
    default: return hasFields(value, ["kind", "basis", "citation_id"]) && isBoundReview(value.basis);
  }
}

function validPart(value: unknown, id: string, request: ChatRequest): value is SupportedChatPart | UnavailableChatPart {
  if (!isRecord(value) || value.id !== id) return false;
  if (value.disposition === "unavailable") {
    return hasFields(value, ["id", "disposition", "reason", "message"]) &&
      member(value.reason, unavailableReasons) && bounded(value.message, 400);
  }
  const { claim, citation, snapshot, evaluated_at: instant, approved_passage: passage, reviewable_claim: review } = value;
  if (value.disposition !== "supported" || !hasFields(value, ["id", "disposition", "claim", "citation",
    "snapshot", "evaluated_at", "approved_passage", "reviewable_claim"]) || !isRecord(claim) ||
    !hasFields(claim, ["kind", "target", "text", "conditional", "citation_id"]) ||
    !bounded(claim.text, 400) || !isKnownTarget(claim.target) || !isBoundReview(review) ||
    claim.kind !== review.kind) return false;
  const basis = "basis" in review ? review.basis : review;
  if (!sameTarget(claim.target, basis.target)) return false;
  if (basis.kind === "general_explanation") {
    if (snapshot !== null || claim.conditional !== false) return false;
  } else if (!isRecord(snapshot) || !hasFields(snapshot, ["snapshot_id", "is_current_profile_revision", "time_certainty"]) ||
    !request.snapshot_id || snapshot.snapshot_id !== request.snapshot_id ||
    typeof snapshot.is_current_profile_revision !== "boolean" || snapshot.time_certainty !== basis.certainty ||
    claim.conditional !== (basis.certainty === "approximate")) return false;
  if ("basis" in review && claim.conditional !== (review.kind === "conditional_interpretation")) return false;
  if (basis.kind === "dasha_fact" ? instant !== basis.evaluated_at : instant !== null) return false;
  if (!("citation_id" in review)) return claim.citation_id === null && citation === null && passage === null;
  return isRecord(citation) && isCitation(citation) && hasFields(citation, ["citation_id", "source_version",
    "language", "tier", "title", "author", "edition", "chapter", "page", "verse", "attribution", "applicability", "content_sha256"]) &&
    /^[a-z]{2,3}(-[A-Za-z0-9]{2,8}){0,3}$/.test(citation.language) && isKnownTarget(citation.applicability) &&
    applicableCitation(citation.applicability, claim.target) && bounded(passage, 1200) &&
    typeof citation.content_sha256 === "string" && /^[a-f0-9]{64}$/.test(citation.content_sha256) &&
    Number(citation.citation_id.split("/")[0].split("@")[1]) === citation.source_version &&
    citation.citation_id === review.citation_id && claim.citation_id === review.citation_id;
}

function validOverview(value: unknown, request: ChatRequest): value is ChartOverview {
  if (!isRecord(value) || !hasFields(value, ["topic", "snapshot", "evaluated_at", "title", "lines", "method", "limitation"])) return false;
  const { topic, snapshot, evaluated_at: at, lines } = value;
  if (!isRecord(topic) || !hasFields(topic, ["kind", "house", "planet"]) ||
    !member(topic.kind, ["birth", "placements", "career", "education", "relationships", "periods",
      "dignity", "D9", "D10", "transits", "house", "ruler", "ruler_dignity", "planet"])) return false;
  return !!request.snapshot_id && isRecord(snapshot) &&
    hasFields(snapshot, ["snapshot_id", "is_current_profile_revision", "time_certainty"]) &&
    snapshot.snapshot_id === request.snapshot_id && snapshot.is_current_profile_revision === true &&
    member(snapshot.time_certainty, ["exact", "approximate"]) &&
    (member(topic.kind, ["house", "ruler", "ruler_dignity"]) ? integer(topic.house, 12) : topic.house === null) &&
    (topic.kind === "planet" ? member(topic.planet, planets) : topic.planet === null) &&
    (member(topic.kind, ["birth", "periods", "career", "transits"]) ? isoInstant(at) : at === null) &&
    bounded(value.title, 80) && bounded(value.method, 220) && bounded(value.limitation, 400) &&
    Array.isArray(lines) && lines.length > 0 && lines.length <= 16 && lines.every(line => bounded(line, 400));
}

function isMultipart(value: unknown, request: ChatRequest): value is MultipartChatResponse {
  if (!isRecord(value)) return false;
  const multi = Object.hasOwn(value, "explanations");
  const extra = multi ? ["generation", "explanations"] :
    Object.hasOwn(value, "generation") ? ["generation", "explanation", "caveat"] : [];
  if (multi) {
    const { parts, explanations, generation } = value;
    if (!Array.isArray(explanations) || explanations.length > 3 || !Array.isArray(parts) ||
      generation !== (explanations.length ? "personalized" : "fallback")) return false;
    const seen = new Set<string>();
    for (const item of explanations) {
      if (!isRecord(item) || !hasFields(item, ["part_id", "explanation", "caveat"]) ||
        typeof item.part_id !== "string" || seen.has(item.part_id) ||
        !bounded(item.explanation, 500) || !bounded(item.caveat, 200)) return false;
      seen.add(item.part_id);
      const part: unknown = parts.find(p => isRecord(p) && p.id === item.part_id);
      if (!isRecord(part) || part.disposition !== "supported" || !isRecord(part.citation) ||
        part.citation.language !== request.language || !isRecord(part.claim) || part.claim.conditional ||
        (part.snapshot !== null && (!isRecord(part.snapshot) || part.snapshot.time_certainty !== "exact" ||
          !part.snapshot.is_current_profile_revision))) return false;
    }
  } else if (extra.length) {
    if (value.generation === "generated") {
      if (value.outcome !== "answered" || !Array.isArray(value.parts) || value.parts.length !== 1 ||
        !isRecord(value.parts[0]) || !isRecord(value.parts[0].citation) ||
        value.parts[0].citation.language !== request.language || !bounded(value.explanation, 500) ||
        (value.parts[0].snapshot === null ? value.caveat !== null : !bounded(value.caveat, 200))) return false;
    } else if (value.generation !== "fallback" || value.explanation !== null || value.caveat !== null) return false;
  }
  const overview = value.overview;
  if ("overview" in value) {
    if (extra.length || !validOverview(overview, request) || !Array.isArray(value.parts) ||
      value.parts.length > 2 || !member(value.outcome, ["answered", "partial"])) return false;
    extra.push("overview");
  }
  if (value.format !== "parts-v1" || value.language !== request.language ||
    !hasFields(value, ["format", "language", "outcome", "parts", "fallback_code", "message", "disclaimer", ...extra]) ||
    !Array.isArray(value.parts) || value.parts.length > 3 ||
    (value.fallback_code === "crisis_support" ? value.disclaimer !== null : !bounded(value.disclaimer, 400))) return false;
  if (value.outcome === "fallback") {
    return value.parts.length === 0 && value.fallback_code !== "answered" &&
      member(value.fallback_code, outcomes) && bounded(value.message, 400);
  }
  if ((!value.parts.length && !overview) || value.fallback_code !== null || value.message !== null) return false;
  const slots = new Set<string>();
  const chartProperties = new Map<string, unknown>();
  let supported = 0;
  let snapshot: SupportedChatPart["snapshot"] = null;
  let instant: string | null = null;
  for (const [index, part] of (value.parts as unknown[]).entries()) {
    if (!validPart(part, `part-${index + 1}`, request)) return false;
    if (part.disposition === "unavailable") continue;
    if (validOverview(overview, request)) {
      const { kind, house } = overview.topic;
      const expected = kind === "career" ? 10 : kind === "education" ? 4 :
        kind === "relationships" ? 7 : kind === "house" ? house : null;
      if (part.claim.kind === "general_explanation") {
        if (index !== 0 || part.claim.target.topic !== "house_general" ||
          part.claim.target.house !== expected) return false;
      } else if (!part.snapshot?.is_current_profile_revision ||
        part.snapshot.time_certainty !== overview.snapshot.time_certainty ||
        (part.evaluated_at && part.evaluated_at !== overview.evaluated_at)) return false;
    }
    supported++;
    const { target } = part.claim;
    const subject = "planet" in target ? target.planet : "body" in target ? target.body : "";
    const concept = subject || ("house" in target ? target.house : "sign" in target ? target.sign :
      target.topic === "dasha" ? target.level : "");
    const scope = target.topic === "planet_general" && target.association ? target.association :
      "dignity" in target ? "dignity" : target.topic;
    const slot = `${part.citation ? "cited" : "fact"}/${scope}/${concept}`;
    if (slots.has(slot)) return false;
    slots.add(slot);
    if (part.snapshot) {
      if (snapshot && (part.snapshot.time_certainty !== snapshot.time_certainty ||
        part.snapshot.is_current_profile_revision !== snapshot.is_current_profile_revision)) return false;
      snapshot = part.snapshot;
      for (const [field, fact] of Object.entries(target)) {
        if (!member(field, ["house", "sign", "dignity", "nakshatra", "pada", "lord", "parent_lord"])) continue;
        const key = `${target.topic === "dasha" ? target.level : subject}/${field}`;
        if (chartProperties.has(key) && chartProperties.get(key) !== fact) return false;
        chartProperties.set(key, fact);
      }
    }
    if (part.evaluated_at) {
      if (instant && instant !== part.evaluated_at) return false;
      instant = part.evaluated_at;
    }
  }
  return value.outcome === (supported === value.parts.length ? "answered" : supported || overview ? "partial" : "unavailable");
}

async function verifyPassage(part: SupportedChatPart | UnavailableChatPart) {
  if (part.disposition !== "supported" || !part.citation) return true;
  const bytes = new TextEncoder().encode(part.approved_passage ?? "");
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  const hex = Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join("");
  return hex === part.citation.content_sha256;
}

export type ReviewInvitation = { partId: string; ticket: string };

export function readReviewInvitation(headers: Headers): ReviewInvitation | undefined {
  const match = /^(part-[123])\.([a-f0-9]{64})$/.exec(headers.get("X-Kundali-Review-Invitation") ?? "");
  return match ? { partId: match[1], ticket: match[2] } : undefined;
}

export type ChoiceAction = "confirm" | "sign" | "house" | "MD" | "AD" | "PD" | "lord" | "dates" | "cancel";
export type ChoicePrompt = { kind: "placement" | "period" | "action" | "confirm"; prompt: string; nonce: string };
export type ChoiceReply = { nonce: string; action: ChoiceAction };

export async function askCompoundChat(
  config: ApiClientConfig, request: ChatRequest, signal: AbortSignal,
  onHeaders?: (headers: Headers) => void,
  prototype = false, reply?: ChoiceReply,
): Promise<ChatResponse | MultipartChatResponse | ChoicePrompt | { cancelled: true }> {
  const response = await apiRequest<unknown>(prototype ? "/chat?format=prototype" : "/chat?format=parts-v1", {
    method: "POST", body: reply ? { ...request, reply } : request, config, signal, onHeaders,
  });
  if (prototype && isRecord(response)) {
    if (reply?.action === "cancel" && response.cancelled === true) return { cancelled: true } as const;
    const { kind, nonce, prompt } = response;
    if (!reply && (kind === "placement" || kind === "period" || kind === "action" || kind === "confirm") &&
      typeof nonce === "string" && /^[\w-]{43}$/.test(nonce) && typeof prompt === "string" && prompt.length <= 512) {
      return { kind, nonce, prompt } satisfies ChoicePrompt;
    }
  }
  // Older deployments ignore the format selector and return the original contract.
  if (isResponse(response, request) && isRecord(response) && !("format" in response)) return response;
  return parseCompoundChat(response, request, signal, true);
}

export function parseSavedAnswer(value: unknown, request: ChatRequest, signal: AbortSignal) {
  signal.throwIfAborted();
  if (isResponse(value, request) && value.calculation) return value;
  return parseCompoundChat(value, request, signal);
}

export function replyLanguage(question: string, preference: Locale): Locale {
  const command = question.trim().toLowerCase().replace(/[?.।]+$/, "");
  if (["in nepali", "please answer in nepali", "say that in nepali", "नेपालीमा", "नेपालीमा बुझाउनुहोस्", "nepali ma"].includes(command)) return "ne";
  if (["in english", "please answer in english", "say that in english", "अंग्रेजीमा"].includes(command)) return "en";
  return preference;
}

export async function parseCompoundChat(value: unknown, request: ChatRequest, signal: AbortSignal, unsaved = false) {
  if (isMultipart(value, request) && (unsaved || !value.generation) &&
    (await Promise.all(value.parts.map(verifyPassage))).every(Boolean)) {
    signal.throwIfAborted();
    return value;
  }
  throw new Error("Invalid grounded chat response");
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
