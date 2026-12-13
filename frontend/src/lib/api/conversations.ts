import { parseCompoundChat, parseSavedAnswer, type ChatResponse, type MultipartChatResponse } from "./chat.ts";
import { ApiClientError, apiRequest, type ApiClientConfig } from "./client.ts";
import type { Locale, TimeCertainty } from "../kundali/types";

export interface SavedConversation {
  id: string;
  title: string;
  scope: "general" | "chart";
  snapshot_id: string | null;
  snapshot_revision: number | null;
  is_current_profile_revision: boolean | null;
  time_certainty: TimeCertainty | null;
  revision: number;
  turn_count: number;
  expires_at: string;
}

export interface SavedTurn {
  id: string;
  position: number;
  question: string;
  language: Locale;
  follow_up: boolean;
  response: MultipartChatResponse | ChatResponse | null;
}

export type FollowUp = { turn_id: string; part_id: string };
export interface TurnSubmission {
  language: Locale;
  expected_revision: number;
  request_id: string;
  question?: string;
  follow_up?: FollowUp;
}

type Call = { config: ApiClientConfig; signal: AbortSignal };
const root = "/conversations";
const invalid = () => new Error("Invalid saved conversation response");
const uuid = (value: unknown): value is string => typeof value === "string" &&
  /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(value);
const record = (value: unknown): value is Record<string, unknown> =>
  !!value && typeof value === "object" && !Array.isArray(value);
const integer = (value: unknown, min: number, max: number): value is number =>
  typeof value === "number" && Number.isSafeInteger(value) && value >= min && value <= max;

function metadata(value: unknown, expectedId?: string): SavedConversation {
  if (!record(value) || !uuid(value.id) || (expectedId && expectedId !== value.id) ||
    typeof value.title !== "string" || !value.title.trim() || [...value.title].length > 80 ||
    !integer(value.revision, 1, 2_147_483_647) || !integer(value.turn_count, 0, 12) ||
    typeof value.expires_at !== "string" || !Number.isFinite(Date.parse(value.expires_at))) throw invalid();
  if (value.scope === "general") {
    if (value.snapshot_id !== null || value.snapshot_revision !== null ||
      value.is_current_profile_revision !== null || value.time_certainty !== null) throw invalid();
  } else if (value.scope !== "chart" || !uuid(value.snapshot_id) ||
    !integer(value.snapshot_revision, 1, 2_147_483_647) || typeof value.is_current_profile_revision !== "boolean" ||
    (value.time_certainty !== "exact" && value.time_certainty !== "approximate" && value.time_certainty !== "unknown")) throw invalid();
  return value as unknown as SavedConversation;
}

async function turn(value: unknown, conversation: SavedConversation, signal: AbortSignal): Promise<SavedTurn> {
  if (!record(value) || !uuid(value.id) || !integer(value.position, 1, conversation.turn_count) ||
    typeof value.question !== "string" || !value.question.trim() || [...value.question].length > 300 ||
    (value.language !== "en" && value.language !== "ne") || typeof value.follow_up !== "boolean") throw invalid();
  const response = value.response === null ? null : await parseSavedAnswer(value.response, {
    question: value.question, language: value.language, snapshot_id: conversation.snapshot_id ?? undefined,
  }, signal);
  if (response && response.outcome !== "answered" && response.outcome !== "partial") throw invalid();
  return { id: value.id, position: value.position, question: value.question,
    language: value.language, follow_up: value.follow_up, response };
}

export async function listSaved(call: Call) {
  const data = await apiRequest<unknown>(`${root}?limit=8`, call);
  if (!record(data) || !Array.isArray(data.items) || data.items.length > 8 || data.next_offset !== null ||
    !integer(data.retention_days, 1, 90)) throw invalid();
  return { items: data.items.map((item) => metadata(item)), retention: data.retention_days };
}

export async function createSaved(call: Call, title: string, snapshotId: string | null) {
  const response = metadata(await apiRequest<unknown>(root, {
    ...call, method: "POST", body: { title, scope: snapshotId ? "chart" : "general",
      snapshot_id: snapshotId, confirm_storage: true },
  }));
  if (response.snapshot_id !== snapshotId || response.turn_count !== 0) throw invalid();
  return response;
}

export async function readSavedTurns(call: Call, id: string, before?: number) {
  const data = await apiRequest<unknown>(`${root}/${id}/turns${before ? `?before=${before}` : ""}`, call);
  if (!record(data) || !Array.isArray(data.items) || data.items.length > 4 ||
    (data.before !== null && !integer(data.before, 1, (before ?? 13) - 1))) throw invalid();
  const conversation = metadata(data.conversation, id);
  const items = await Promise.all(data.items.map((item) => turn(item, conversation, call.signal)));
  if (items.some((item, index) => item.position >= (before ?? 13) ||
    (index > 0 && items[index - 1].position >= item.position)) ||
    (data.before !== null && items[0]?.position !== data.before)) throw invalid();
  return { conversation, items, before: data.before };
}

export async function sendSaved(call: Call, id: string, body: TurnSubmission, onHeaders?: (headers: Headers) => void) {
  const data = await apiRequest<unknown>(`${root}/${id}/turns`, { ...call, method: "POST", body, onHeaders });
  if (!record(data) || (data.turn === null) === (data.transient_response === null)) throw invalid();
  const conversation = metadata(data.conversation, id);
  const item = data.turn === null ? null : await turn(data.turn, conversation, call.signal);
  if (item && (item.language !== body.language || (body.question && body.question !== item.question) ||
    item.follow_up !== !!body.follow_up)) throw invalid();
  const transient = data.transient_response === null ? null : await parseCompoundChat(data.transient_response, {
    language: body.language, question: body.question ?? "", snapshot_id: conversation.snapshot_id ?? undefined,
  }, call.signal);
  if (transient && (transient.outcome === "answered" || transient.outcome === "partial")) throw invalid();
  return { conversation, item, transient };
}

export async function renameSaved(call: Call, conversation: SavedConversation, title: string) {
  return metadata(await apiRequest<unknown>(`${root}/${conversation.id}`, {
    ...call, method: "PATCH", body: { title, expected_revision: conversation.revision },
  }), conversation.id);
}

export async function deleteSaved(call: Call, id: string) {
  await apiRequest<null>(`${root}/${id}`, { ...call, method: "DELETE" });
}

export function savedError(error: unknown) {
  if (!(error instanceof ApiClientError)) return "unavailable";
  if (error.status === 404) return "expired";
  if (error.status === 401 || error.status === 403) return "access";
  if (error.status === 409) {
    switch (error.message) {
      case "conversation_limit": return "conversationLimit";
      case "turn_limit": return "turnLimit";
      case "follow_up_unavailable": return "followUpUnavailable";
      default: return "stale";
    }
  }
  if (error.status === 429) return "rateLimit";
  return "unavailable";
}
