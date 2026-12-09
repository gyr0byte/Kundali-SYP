import { ApiClientError, apiRequest, type ApiClientConfig } from "./client.ts";

export const transitBodies = ["sun", "moon", "mars", "mercury", "jupiter", "venus", "saturn", "rahu", "ketu"] as const;
export const alertEventTypes = ["ingress", "station_direct", "station_retro"] as const;
const ayanamshas = ["lahiri", "lahiri_1940", "raman", "krishnamurti"] as const;
const nodes = ["mean", "true"] as const;
const bodySources = ["swieph", "moshier"] as const;
const sources = [...bodySources, "mixed"] as const;
const directions = ["direct", "retrograde"] as const;
const motions = [...directions, "stationary"] as const;
const certainties = ["exact", "approximate", "unknown"] as const;
const states = ["established", "conditional", "unavailable"] as const;
export const alertPageSize = 20;
export const defaultIngressDays = 30;
export const maxIngressDays = 90;
export const maxIngressBodyDays = 270;

export type TransitBody = typeof transitBodies[number];
export type AlertEventType = typeof alertEventTypes[number];
type BodySource = typeof bodySources[number];
type Source = typeof sources[number];
type Certainty = typeof certainties[number];
export type TransitSettings = { ayanamsha: typeof ayanamshas[number]; node_type: typeof nodes[number] };
type Position = {
  body: TransitBody; longitude: number; sign_index: number; speed: number;
  motion: typeof motions[number]; ephemeris_source: BodySource;
};
export type TransitPositions = {
  at_utc: string; julian_day: number; engine_version: string; settings: TransitSettings;
  ephemeris_source: Source; positions: Position[];
};
type EventFields = {
  event_id: string; body: TransitBody; at_utc: string; from_sign_index: number; to_sign_index: number;
  direction: typeof directions[number]; ephemeris_source: BodySource;
};
export type Ingresses = {
  evaluated_at: string; start_utc: string; end_utc_exclusive: string; engine_version: string;
  method: "ingress-v1"; settings: TransitSettings; ephemeris_sources: Partial<Record<TransitBody, BodySource>>;
  events: (EventFields & { boundary_longitude: number })[];
};
export type HouseOverlay = {
  status: typeof states[number];
  possibilities: { reference_sign_index: number; houses: { body: TransitBody; house: number }[] }[];
};
export type TransitOverlay = TransitPositions & {
  snapshot: {
    snapshot_id: string; schema_version: number; profile_revision: number; is_current_profile_revision: boolean;
    time_certainty: Certainty; ephemeris_source: Source | null; natal_engine_version: string | null;
    moon_window_method: "moon-civil-window-v1" | null;
  };
  house_system: "whole_sign"; node_type_source: "snapshot" | "transit_default";
  lagna_boundary_sensitive: boolean | null; lagna: HouseOverlay; natal_moon: HouseOverlay;
};
export type AlertSubscription = {
  id: string; snapshot_id: string | null; event_type: AlertEventType; bodies: TransitBody[];
  enabled: boolean; created_at: string; effective_at: string;
  email_enabled: boolean; email_availability: "simulation" | "unavailable";
};
export type AlertNotification = {
  id: string; subscription_id: string; event: EventFields & { event_type: AlertEventType; settings: TransitSettings };
  lagna_house: number | null; moon_house: number | null; created_at: string; read_at: string | null;
};
export type AlertPage<T> = { items: T[]; total: number; limit: number; offset: number };
export type InboxState = "all" | "read" | "unread";
type Guard<T> = (value: unknown) => value is T;
type JsonObject = Record<string, unknown>;

const obj = (v: unknown): v is JsonObject => typeof v === "object" && v !== null && !Array.isArray(v);
const member = <T extends string>(v: unknown, values: readonly T[]): v is T =>
  typeof v === "string" && (values as readonly string[]).includes(v);
const finite = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
const int = (v: unknown, min: number, max = Number.MAX_SAFE_INTEGER): v is number =>
  finite(v) && Number.isSafeInteger(v) && v >= min && v <= max;
const str = (v: unknown): v is string => typeof v === "string" && v.length > 0 && v.length <= 160;
const stamp = (v: unknown): v is string => typeof v === "string" &&
  /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|[+-]\d\d:\d\d)$/.test(v) && Number.isFinite(Date.parse(v));
export const isSnapshotId = (v: unknown): v is string => typeof v === "string" &&
  /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(v);
const sign = (v: unknown): v is number => int(v, 0, 11);
const house = (v: unknown): v is number => int(v, 1, 12);
const distinct = <T>(values: T[]): boolean => new Set(values).size === values.length;
const settings = (v: unknown): v is TransitSettings => obj(v) && member(v.ayanamsha, ayanamshas) && member(v.node_type, nodes);
const position = (v: unknown): v is Position => obj(v) && member(v.body, transitBodies) &&
  finite(v.longitude) && v.longitude >= 0 && v.longitude < 360 && sign(v.sign_index) &&
  finite(v.speed) && member(v.motion, motions) && member(v.ephemeris_source, bodySources);
export const isPositions = (v: unknown): v is TransitPositions => obj(v) && stamp(v.at_utc) && finite(v.julian_day) &&
  str(v.engine_version) && settings(v.settings) && member(v.ephemeris_source, sources) &&
  Array.isArray(v.positions) && v.positions.length === 9 && v.positions.every(position) && distinct(v.positions.map(p => p.body));
const eventFields = (v: unknown): v is EventFields & JsonObject => obj(v) && str(v.event_id) && member(v.body, transitBodies) &&
  stamp(v.at_utc) && sign(v.from_sign_index) && sign(v.to_sign_index) && member(v.direction, directions) &&
  member(v.ephemeris_source, bodySources);
const crossing = (v: EventFields) =>
  v.to_sign_index === (v.from_sign_index + (v.direction === "direct" ? 1 : 11)) % 12;
const ingress = (v: unknown): v is Ingresses["events"][number] => obj(v) && eventFields(v) && crossing(v) &&
  v.boundary_longitude === (v.direction === "direct" ? v.to_sign_index : v.from_sign_index) * 30;
export const isIngresses = (v: unknown): v is Ingresses => obj(v) && stamp(v.evaluated_at) && stamp(v.start_utc) &&
  stamp(v.end_utc_exclusive) && Date.parse(v.end_utc_exclusive) > Date.parse(v.start_utc) &&
  str(v.engine_version) && v.method === "ingress-v1" && settings(v.settings) && obj(v.ephemeris_sources) &&
  Object.entries(v.ephemeris_sources).every(([key, source]) => member(key, transitBodies) && member(source, bodySources)) &&
  Array.isArray(v.events) && v.events.length <= 1000 && v.events.every(ingress) && distinct(v.events.map(e => e.event_id));
const possibility = (v: unknown): v is HouseOverlay["possibilities"][number] => obj(v) && sign(v.reference_sign_index) &&
  Array.isArray(v.houses) && v.houses.length === 9 && v.houses.every(h => obj(h) && member(h.body, transitBodies) && house(h.house)) &&
  distinct(v.houses.map(h => h.body));
const overlay = (v: unknown): v is HouseOverlay => obj(v) && member(v.status, states) && Array.isArray(v.possibilities) &&
  v.possibilities.length <= 12 && v.possibilities.every(possibility) && distinct(v.possibilities.map(p => p.reference_sign_index)) &&
  (v.status === "unavailable" ? v.possibilities.length === 0 : v.status === "established" ? v.possibilities.length === 1 : v.possibilities.length > 0);
export const isOverlay = (v: unknown): v is TransitOverlay => obj(v) &&
  obj(v.snapshot) && isSnapshotId(v.snapshot.snapshot_id) && int(v.snapshot.schema_version, 1, 2) &&
  int(v.snapshot.profile_revision, 1) && typeof v.snapshot.is_current_profile_revision === "boolean" &&
  member(v.snapshot.time_certainty, certainties) && (v.snapshot.ephemeris_source === null || member(v.snapshot.ephemeris_source, sources)) &&
  (v.snapshot.natal_engine_version === null || str(v.snapshot.natal_engine_version)) &&
  (v.snapshot.moon_window_method === null || v.snapshot.moon_window_method === "moon-civil-window-v1") &&
  v.house_system === "whole_sign" && member(v.node_type_source, ["snapshot", "transit_default"]) &&
  (v.lagna_boundary_sensitive === null || typeof v.lagna_boundary_sensitive === "boolean") &&
  overlay(v.lagna) && overlay(v.natal_moon) &&
  (v.snapshot.time_certainty !== "unknown" || v.lagna.status === "unavailable") &&
  (v.snapshot.time_certainty !== "approximate" || [v.lagna, v.natal_moon].every(h => h.status !== "established")) && isPositions(v);
export const isSubscription = (v: unknown): v is AlertSubscription => obj(v) && isSnapshotId(v.id) &&
  (v.snapshot_id === null || isSnapshotId(v.snapshot_id)) && member(v.event_type, alertEventTypes) &&
  Array.isArray(v.bodies) && v.bodies.length >= 1 && v.bodies.length <= 9 &&
  v.bodies.every(b => member(b, transitBodies)) && distinct(v.bodies) && typeof v.enabled === "boolean" &&
  typeof v.email_enabled === "boolean" && (v.email_availability === "simulation" || v.email_availability === "unavailable") &&
  stamp(v.created_at) && stamp(v.effective_at);
const notificationEvent = (v: unknown): v is AlertNotification["event"] => obj(v) && eventFields(v) &&
  settings(v.settings) && member(v.event_type, alertEventTypes) && (v.event_type === "ingress" ? crossing(v) :
    v.from_sign_index === v.to_sign_index && v.direction === (v.event_type === "station_direct" ? "direct" : "retrograde"));
export const isNotification = (v: unknown): v is AlertNotification => obj(v) && isSnapshotId(v.id) &&
  isSnapshotId(v.subscription_id) && notificationEvent(v.event) && (v.lagna_house === null || house(v.lagna_house)) &&
  (v.moon_house === null || house(v.moon_house)) && stamp(v.created_at) && (v.read_at === null || stamp(v.read_at));

const page = <T extends { id: string }>(item: Guard<T>, offset: number): Guard<AlertPage<T>> =>
  (v: unknown): v is AlertPage<T> => obj(v) && int(v.total, 0) && v.limit === alertPageSize && v.offset === offset &&
    Array.isArray(v.items) && v.items.length <= alertPageSize && v.items.every(item) && distinct(v.items.map(i => i.id));

async function checked<T>(path: string, validate: Guard<T>, config: ApiClientConfig, signal: AbortSignal,
  options?: { method: "POST" | "PATCH"; body: unknown }): Promise<T> {
  const value = await apiRequest<unknown>(path, { ...options, config, signal });
  if (!validate(value)) throw new ApiClientError({ code: "HTTP_ERROR", status: null, message: "Invalid response contract" });
  return value;
}

export function readTransitPositions(config: ApiClientConfig, at: string | undefined, signal: AbortSignal) {
  return checked(`/transits/positions${at ? `?${new URLSearchParams({ date: at })}` : ""}`, isPositions, config, signal);
}
export function readIngresses(config: ApiClientConfig, query: URLSearchParams, signal: AbortSignal) {
  return checked(`/transits/upcoming?${query}`, isIngresses, config, signal);
}
export function readTransitOverlay(config: ApiClientConfig, id: string, at: string | undefined, signal: AbortSignal) {
  return checked(`/charts/${encodeURIComponent(id)}/transits${at ? `?${new URLSearchParams({ date: at })}` : ""}`,
    (v): v is TransitOverlay => isOverlay(v) && v.snapshot.snapshot_id.toLowerCase() === id.toLowerCase(), config, signal);
}
export function listSubscriptions(config: ApiClientConfig, offset: number, signal: AbortSignal) {
  return checked(`/alerts/subscriptions?limit=${alertPageSize}&offset=${offset}`, page(isSubscription, offset), config, signal);
}
export function listNotifications(config: ApiClientConfig, offset: number, state: InboxState, signal: AbortSignal) {
  return checked(`/alerts/notifications?limit=${alertPageSize}&offset=${offset}${state === "all" ? "" : `&state=${state}`}`,
    page(isNotification, offset), config, signal);
}
export function subscribeTransit(config: ApiClientConfig, body: { bodies: TransitBody[]; event_type: AlertEventType; snapshot_id: string | null; opt_in: true }, signal: AbortSignal) {
  return checked("/alerts/subscribe", isSubscription, config, signal, { method: "POST", body });
}
export function patchSubscription(config: ApiClientConfig, id: string, body: { bodies: TransitBody[] } | { enabled: boolean } | { email_enabled: boolean }, signal: AbortSignal) {
  return checked(`/alerts/subscriptions/${encodeURIComponent(id)}`, (v): v is AlertSubscription => isSubscription(v) && v.id === id &&
    (!("email_enabled" in body) || v.email_enabled === body.email_enabled),
    config, signal, { method: "PATCH", body });
}
export function deleteSubscription(config: ApiClientConfig, id: string, signal: AbortSignal) {
  return apiRequest<null>(`/alerts/subscriptions/${encodeURIComponent(id)}`, { method: "DELETE", config, signal });
}
export function setNotificationRead(config: ApiClientConfig, id: string, read: boolean, signal: AbortSignal) {
  return checked(`/alerts/notifications/${encodeURIComponent(id)}`, (v): v is AlertNotification => isNotification(v) && v.id === id && (v.read_at !== null) === read,
    config, signal, { method: "PATCH", body: { read } });
}
