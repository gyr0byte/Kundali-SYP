import assert from "node:assert/strict";
import { test } from "node:test";
import { readMonth } from "../api/calendar.ts";
import { focusIndex, normalizeJump, shiftMonth, todayIn } from "./calendar.ts";

test("month jumps discard the old day without overflowing February or BS day 32", () => {
  assert.equal(shiftMonth("2024-01-31", 1), "2024-02-01");
  assert.equal(shiftMonth("2082-01-01", -1), "2081-12-01");
  assert.equal(shiftMonth("2082-02-32", 1), "2082-03-01");
  assert.equal(shiftMonth("2026-12-31", 1), "2027-01-01");
  assert.equal(normalizeJump(" २०८२-०६-०६ "), "2082-06-06");
});

test("today follows the location independently of browser zone", () => {
  const clock = new Date("2024-02-28T18:15:00Z");
  assert.equal(todayIn("Asia/Kathmandu", clock), "2024-02-29");
  assert.equal(todayIn("America/New_York", clock), "2024-02-28");
  assert.equal(todayIn("wrong", clock), "");
});

test("date focus stays in the month and respects short first and last rows", () => {
  assert.equal(focusIndex("Home", 1, 31, 2), 0);
  assert.equal(focusIndex("End", 1, 31, 2), 4);
  assert.equal(focusIndex("ArrowDown", 18, 31, 2), 25);
  assert.equal(focusIndex("End", 29, 31, 2), 30);
  assert.equal(focusIndex("ArrowUp", 1, 31, 2), 0);
  assert.equal(focusIndex("Enter", 1, 31, 2), null);
});

test("month rejects mismatched dates and preserves unavailable events and worker errors", async () => {
  const signal = new AbortController().signal;
  const query = { calendar: "AD", date: "2024-02-01", timezone: "UTC" };
  const days = Array.from({ length: 29 }, (_, i) => ({ ad: "2024-02-" + String(i + 1).padStart(2, "0"), bs: null }));
  const read = response => readMonth({ getAccessToken: async () => "mock", fetchImpl: async () => response }, query, signal);
  const month = { days, timezone: "UTC", events: null };
  assert.deepEqual(await read(Response.json(month)), month);
  await assert.rejects(read(Response.json({ ...month, days: days.slice(1) })), /mismatch/);
  await assert.rejects(read(Response.json({ ...month, timezone: "Asia/Kathmandu" })), /mismatch/);
  await assert.rejects(read(Response.json({ detail: { code: "busy" } }, { status: 503, headers: { "Retry-After": "1" } })),
    error => error.responseCode === "busy" && error.retryAfterSeconds === 1);
});
