import assert from "node:assert/strict";
import { test } from "node:test";
import { resolve } from "node:path";
import { chromium } from "playwright";
import { mockAcceptanceSignIn, signInWithAcceptanceFixture } from "./acceptance-fixtures.mjs";
import { SAMPLE_NORTH_LONDON_CHART_FACTS, SAMPLE_NORTH_LONDON_PROFILE } from "../src/lib/kundali/sample-north-london.ts";

const origin = process.env.KUNDALI_HISTORY_ORIGIN ?? "http://127.0.0.1:3170";
const backend = process.env.KUNDALI_HISTORY_BACKEND ?? "http://127.0.0.1:8995";
const stamp = "2026-12-09T00:00:00Z";
const uuid = n => `11111111-1111-4111-8111-${String(n).padStart(12, "0")}`;

test("saved chart history, read-only reopening, comparison and responsive Nepali view", { timeout: 90_000 }, async () => {
  const browser = await chromium.launch();
  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, reducedMotion: "reduce" });
    const user = { id: uuid(1), email: "history@example.test", is_active: true, language: "en", role: "user", created_at: stamp };
    const profile = { ...SAMPLE_NORTH_LONDON_PROFILE, id: uuid(2), owner_id: user.id,
      label: "Synthetic owner profile", created_at: stamp, updated_at: stamp, is_synthetic_sample: false };
    const rows = [4, 3].map((n, index) => ({
      snapshot_id: uuid(n), profile_id: profile.id, profile_revision: 2 - index, schema_version: 1,
      is_current_profile_revision: index === 0, created_at: stamp,
      metadata: { time_certainty: "exact", ayanamsha: index === 0 ? "raman" : "lahiri",
        node_type: "mean", house_system: "whole_sign", engine: "fixture", ephemeris_source: "swieph" },
    }));
    let missing = false;
    const requests = [];
    await mockAcceptanceSignIn(context, user);
    await context.route(`${backend}/api/v1/**`, route => {
      const { pathname, searchParams } = new URL(route.request().url());
      const headers = { "Access-Control-Allow-Origin": origin, "Access-Control-Allow-Headers": "Authorization, Content-Type",
        "Access-Control-Allow-Methods": "GET, OPTIONS", "Cache-Control": "no-store" };
      if (route.request().method() === "OPTIONS") return route.fulfill({ status: 204, headers });
      requests.push(route.request().method());
      const json = (value, status = 200) => route.fulfill({ status, json: value, headers });
      if (pathname === "/api/v1/profiles") return json({ items: [profile], limit: 20, offset: 0, total: 1 });
      if (pathname === "/api/v1/charts") {
        const offset = Number(searchParams.get("offset") ?? 0);
        return json({ items: rows.slice(offset, offset + 1), limit: 1, offset, next_offset: offset === 0 ? 1 : null });
      }
      if (pathname.endsWith("/dignity")) {
        return json({
          snapshot_id: pathname.split("/").at(-2), rule_set: "parashara-ch3-v1", time_certainty: "exact",
          placements: [{ planet: "Sun", classification: "exalted", status: "established" }],
        });
      }
      const row = rows.find(item => pathname.endsWith(item.snapshot_id));
      if (!row || missing) return json({ detail: "Item not found" }, 404);
      const { metadata, ...snapshot } = row;
      return json({ ...snapshot, time_certainty: "exact", profile_updated_at: stamp, input_calendar: "AD",
        chart: { ...SAMPLE_NORTH_LONDON_CHART_FACTS,
          settings: { ...SAMPLE_NORTH_LONDON_CHART_FACTS.settings, ayanamsha: metadata.ayanamsha } } });
    });
    const page = await context.newPage();
    await signInWithAcceptanceFixture(page, origin, "/user/history", user);
    const main = page.getByRole("main");
    await main.getByRole("heading", { name: "Saved charts", exact: true }).waitFor();
    await main.getByRole("combobox", { name: "Birth profile", exact: true }).selectOption(profile.id);
    await main.getByRole("button", { name: "Select for comparison" }).click();
    await main.getByRole("button", { name: "Next page" }).click();
    await main.getByText("Historical revision", { exact: false }).waitFor();
    await main.getByRole("button", { name: "Reopen" }).click();
    await main.getByRole("heading", { name: "Saved calculation", exact: true }).waitFor();
    await main.getByRole("cell", { name: "Exalted", exact: true }).waitFor();
    await main.getByText(/keeps the current workspace chart/).waitFor();
    await main.getByRole("button", { name: "Back to saved charts" }).click();
    await main.getByRole("button", { name: "Select for comparison" }).click();
    await main.getByRole("button", { name: "Compare selected charts" }).click();
    await main.getByRole("heading", { name: "Placement differences" }).waitFor();
    assert.equal(await main.getByRole("article", { name: /^Chart [AB]$/ }).count(), 2);
    if (process.env.KUNDALI_HISTORY_SCREENSHOTS) {
      await page.screenshot({ path: resolve(process.env.KUNDALI_HISTORY_SCREENSHOTS, "history-compare-en.png"), fullPage: true });
    }
    await page.setViewportSize({ width: 375, height: 812 });
    await page.getByRole("button", { name: "नेपाली", exact: true }).click();
    await main.getByRole("heading", { name: "गणनाको तुलना" }).waitFor();
    await main.getByText("ग्रहको राशि स्थिति · उच्च", { exact: true }).first().waitFor();
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    if (process.env.KUNDALI_HISTORY_SCREENSHOTS) {
      await page.screenshot({ path: resolve(process.env.KUNDALI_HISTORY_SCREENSHOTS, "history-compare-ne.png"), fullPage: true });
    }
    await page.getByRole("button", { name: "EN", exact: true }).click();
    await main.getByRole("button", { name: "Back to saved charts" }).click();
    missing = true;
    await main.getByRole("button", { name: "Reopen" }).click();
    await main.getByRole("alert").filter({ hasText: /could not be opened/ }).waitFor();
    assert.ok(requests.every(method => method === "GET"));
  } finally { await browser.close(); }
});
