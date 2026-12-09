import assert from "node:assert/strict";
import { test } from "node:test";
import { compareChartPlacements, signedLongitudeDifference } from "./compare-charts.ts";

test("longitude differences use the shortest signed arc", () => {
  assert.equal(signedLongitudeDifference(359, 1), 2);
  assert.equal(signedLongitudeDifference(1, 359), -2);
  assert.equal(signedLongitudeDifference(0, 180), -180);
  assert.equal(signedLongitudeDifference(359, 359), 0);
});

test("comparison preserves unknown placements and conditional houses", () => {
  const a = { time_certainty: "exact", chart: { facts: [{ type: "placement", planet: "Sun", longitude: 359, house: 2 }] } };
  const b = { time_certainty: "approximate", chart: { facts: [{ type: "placement", planet: "Sun", longitude: 1, house: 3 }] } };
  assert.equal(compareChartPlacements(a, b)[0].difference, 2);
  assert.equal(compareChartPlacements(a, b)[0].houseChanged, null);
  assert.equal(compareChartPlacements(a, { ...b, time_certainty: "exact" })[0].houseChanged, true);
  assert.equal(compareChartPlacements(a, { time_certainty: "unknown", moon: {} })[0].difference, null);
});
