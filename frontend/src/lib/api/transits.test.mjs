import assert from "node:assert/strict";
import { test } from "node:test";
import { isIngresses, isNotification, isOverlay, isPositions, isSubscription, listNotifications,
  readTransitPositions, transitBodies } from "./transits.ts";

const at = "2026-02-01T00:00:00Z";
const id = "2b97cfa1-a291-45b4-a72d-2f8076067440";
const settings = { ayanamsha: "lahiri", node_type: "mean" };
const positions = { at_utc: at, julian_day: 2461000, engine_version: "fixture", settings,
  ephemeris_source: "swieph", positions: transitBodies.map(body => ({ body, longitude: 1,
    sign_index: 0, speed: 1, motion: "direct", ephemeris_source: "swieph" })) };
const crossing = { event_id: "fixture-crossing", at_utc: at, body: "saturn", from_sign_index: 0,
  to_sign_index: 11, direction: "retrograde", ephemeris_source: "swieph" };

test("transit validators enforce eligible evidence, motion and stable shapes", () => {
  assert.ok(isPositions(positions));
  assert.ok(!isPositions({ ...positions, positions: [...positions.positions.slice(1), positions.positions[1]] }));
  const possible = reference_sign_index => ({ reference_sign_index, houses: transitBodies.map(body => ({ body, house: 1 })) });
  const overlay = { ...positions, snapshot: { snapshot_id: id, schema_version: 2, profile_revision: 1,
    time_certainty: "unknown", ephemeris_source: "swieph", natal_engine_version: null,
    moon_window_method: "moon-civil-window-v1", is_current_profile_revision: false },
    house_system: "whole_sign", node_type_source: "transit_default", lagna_boundary_sensitive: null,
    lagna: { status: "unavailable", possibilities: [] }, natal_moon: { status: "conditional", possibilities: [possible(1), possible(2)] } };
  assert.ok(isOverlay(overlay));
  assert.ok(!isOverlay({ ...overlay, lagna: { status: "established", possibilities: [possible(1)] } }));
  assert.ok(!isOverlay({ ...overlay, natal_moon: { ...overlay.natal_moon, status: "established" } }));

  const search = { evaluated_at: at, start_utc: at, end_utc_exclusive: "2026-02-02T00:00:00Z", settings,
    engine_version: "fixture", method: "ingress-v1", ephemeris_sources: { saturn: "swieph" },
    events: [{ ...crossing, boundary_longitude: 0 }] };
  assert.ok(isIngresses(search));
  assert.ok(!isIngresses({ ...search, method: "station-v1" }));
  assert.ok(!isIngresses({ ...search, events: [{ ...search.events[0], to_sign_index: 9 }] }));

  const alert = { id, subscription_id: id, event: { ...crossing, settings, event_type: "station_retro", to_sign_index: 0 },
    read_at: null, lagna_house: null, moon_house: 4, created_at: at };
  assert.ok(isNotification(alert));
  assert.ok(!isNotification({ ...alert, event: { ...alert.event, to_sign_index: 11 } }));
  assert.ok(!isNotification({ ...alert, lagna_house: 13 }));
  assert.ok(isSubscription({ id, snapshot_id: null, event_type: "station_direct", enabled: true,
    email_enabled: false, email_availability: "unavailable", created_at: at, effective_at: at, bodies: ["saturn"] }));
  assert.ok(!isSubscription({ id, snapshot_id: null, event_type: "ingress", enabled: true,
    email_enabled: false, email_availability: "unavailable", created_at: at, effective_at: at, bodies: ["saturn", "saturn"] }));
  assert.ok(!isSubscription({ id, snapshot_id: null, event_type: "ingress", enabled: true,
    email_enabled: true, email_availability: "live", created_at: at, effective_at: at, bodies: ["saturn"] }));
});

test("checked requests respect Retry-After and reject mismatched pagination", async () => {
  const signal = new AbortController().signal;
  const config = { getAccessToken: async () => "mock", fetchImpl: async () => new Response(null, { status: 503,
    headers: { "Retry-After": "12" } }) };
  await assert.rejects(readTransitPositions(config, undefined, signal), error => error.status === 503 && error.retryAfterSeconds === 12);
  await assert.rejects(listNotifications({ ...config, fetchImpl: async () => Response.json({ items: [], total: 20, limit: 20, offset: 0 }) },
    20, "all", signal), error => error.code === "HTTP_ERROR");
});
