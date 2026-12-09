import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import { resolve } from "node:path";
import { chromium, firefox, webkit } from "playwright";
import { mockAcceptanceSignIn, signInWithAcceptanceFixture } from "./acceptance-fixtures.mjs";
import { SAMPLE_NORTH_LONDON_CHART_FACTS, SAMPLE_NORTH_LONDON_PROFILE } from "../src/lib/kundali/sample-north-london.ts";

const origin = process.env.KUNDALI_HISTORY_ORIGIN ?? "http://127.0.0.1:3170";
const backend = process.env.KUNDALI_HISTORY_BACKEND ?? "http://127.0.0.1:8995";
const stamp = "2026-12-09T00:00:00Z";
const uuid = n => `11111111-1111-4111-8111-${String(n).padStart(12, "0")}`;
const engines = { chromium, firefox, webkit };

for (const engine of (process.env.KUNDALI_HISTORY_ENGINES ?? "chromium").split(",")) {
  test(`${engine}: saved chart history, read-only reopening, comparisons and bilingual downloads`,
    { timeout: 90_000 }, () => verifyHistory(engine));
}

async function verifyHistory(engine) {
  const browser = await engines[engine].launch();
  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, reducedMotion: "reduce" });
    const user = { id: uuid(1), email: "history@example.test", is_active: true, language: "en", role: "user", created_at: stamp };
    const profile = { ...SAMPLE_NORTH_LONDON_PROFILE, id: uuid(2), owner_id: user.id,
      label: "Synthetic owner profile for testing long labels and privacy-safe chart filenames",
      created_at: stamp, updated_at: stamp, is_synthetic_sample: false };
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
        return json({ items: rows.slice(offset, offset + 1), limit: 1, offset, next_offset: offset + 1 < rows.length ? offset + 1 : null });
      }
      if (pathname.endsWith("/dignity")) {
        return json({
          snapshot_id: pathname.split("/").at(-2), rule_set: "parashara-ch3-v1", time_certainty: "exact",
          placements: [{ planet: "Jupiter", classification: "exalted", status: "established" }],
        });
      }
      const row = rows.find(item => pathname.endsWith(item.snapshot_id));
      if (!row || missing) return json({ detail: "Item not found" }, 404);
      const { metadata, ...snapshot } = row;
      if (metadata.time_certainty === "unknown") return json({
        ...snapshot, time_certainty: "unknown", profile_updated_at: stamp, input_calendar: "AD",
        moon: { chart_id: "fixture-moon", method: "moon-civil-window-v1", ayanamsha: "lahiri",
          ephemeris_source: "swieph", utc_intervals: [], duration_seconds: 86400,
          signs: { status: "stable", possible: [1] }, nakshatras: { status: "unavailable", possible: [] },
          padas: { status: "unavailable", possible: [] } },
      });
      return json({ ...snapshot, time_certainty: "exact", profile_updated_at: stamp, input_calendar: "AD",
        chart: { ...SAMPLE_NORTH_LONDON_CHART_FACTS,
          settings: { ...SAMPLE_NORTH_LONDON_CHART_FACTS.settings, ayanamsha: metadata.ayanamsha } } });
    });
    const page = await context.newPage();
    async function download(button, expected, file) {
      const event = page.waitForEvent("download");
      await button.click();
      const item = await event;
      assert.equal(item.suggestedFilename(), expected);
      assert.equal(await item.failure(), null);
      const bytes = await readFile(await item.path());
      if (expected.endsWith(".png")) {
        assert.equal(bytes.subarray(1, 4).toString(), "PNG");
        assert.equal(bytes.readUInt32BE(16), 1200);
        assert.equal(bytes.readUInt32BE(20), 1200);
      } else {
        assert.equal(bytes.subarray(0, 8).toString(), "%PDF-1.4");
        assert.ok(bytes.includes(Buffer.from("/Count 1")));
      }
      if (process.env.KUNDALI_EXPORT_ARTIFACTS) {
        await item.saveAs(resolve(process.env.KUNDALI_EXPORT_ARTIFACTS, file));
      }
    }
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
    const saved = main.getByRole("article", { name: "Saved calculation" });
    await page.evaluate(() => {
      const original = HTMLCanvasElement.prototype.toBlob;
      HTMLCanvasElement.prototype.toBlob = function (callback, ...args) {
        HTMLCanvasElement.prototype.toBlob = original;
        window.finishHeldChart = () => new Promise(resolve => original.call(this, blob => {
          callback(blob);
          requestAnimationFrame(resolve);
        }, ...args));
      };
    });
    await saved.getByRole("button", { name: "Download PNG" }).click();
    await page.waitForFunction(() => Boolean(window.finishHeldChart));
    await saved.getByRole("button", { name: "Cancel download" }).click();
    let cancelledDownload = false;
    const unexpected = () => { cancelledDownload = true; };
    page.on("download", unexpected);
    await page.evaluate(() => window.finishHeldChart());
    assert.equal(cancelledDownload, false);
    page.off("download", unexpected);
    await saved.getByText("Download cancelled.", { exact: true }).waitFor();
    await download(saved.getByRole("button", { name: "Download PNG" }), "kundali-chart-north.png", "north-en.png");
    await download(saved.getByRole("button", { name: "Download PDF" }), "kundali-chart-north.pdf", "historical-north-en.pdf");
    await saved.getByRole("button", { name: "South Indian", exact: true }).click();
    await download(saved.getByRole("button", { name: "Download PNG" }), "kundali-chart-south.png", "south-en.png");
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
    const nepaliChart = main.getByRole("article", { name: "कुण्डली क" });
    await download(nepaliChart.getByRole("button", { name: "PDF डाउनलोड गर्नुहोस्" }), "kundali-chart-north.pdf", "north-ne.pdf");
    await download(nepaliChart.getByRole("button", { name: "PNG डाउनलोड गर्नुहोस्" }), "kundali-chart-north.png", "north-ne.png");
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    if (process.env.KUNDALI_HISTORY_SCREENSHOTS) {
      await page.screenshot({ path: resolve(process.env.KUNDALI_HISTORY_SCREENSHOTS, "history-compare-ne.png"), fullPage: true });
    }
    await page.getByRole("button", { name: "EN", exact: true }).click();
    await main.getByRole("button", { name: "Back to saved charts" }).click();
    missing = true;
    await main.getByRole("button", { name: "Reopen" }).click();
    await main.getByRole("alert").filter({ hasText: /could not be opened/ }).waitFor();
    missing = false;
    rows.push({
      ...rows[1], snapshot_id: uuid(5), schema_version: 2,
      metadata: { ...rows[1].metadata, time_certainty: "unknown" },
    });
    await main.getByRole("button", { name: "Back to saved charts" }).click();
    await main.getByRole("button", { name: "Previous page" }).click();
    await main.getByRole("button", { name: "Next page" }).click();
    await main.getByRole("button", { name: "Next page" }).click();
    await main.getByRole("button", { name: "Reopen" }).click();
    await main.getByText("Dignity is unavailable when only a Moon window is known.").waitFor();
    assert.equal(await main.getByRole("button", { name: "Download PNG" }).count(), 0);
    assert.equal(await main.getByRole("button", { name: "Download PDF" }).count(), 0);
    assert.ok(requests.every(method => method === "GET"));
  } finally { await browser.close(); }
}

test("chromium: an account switch cancels an in-flight saved-chart request", { timeout: 60_000 }, async () => {
  const browser = await chromium.launch();
  const held = Promise.withResolvers();
  const release = Promise.withResolvers();
  try {
    const context = await browser.newContext();
    const account = { id: uuid(11), email: "first-history@example.test", is_active: true, language: "en", role: "user", created_at: stamp };
    const peer = { ...account, id: uuid(12), email: "second-history@example.test" };
    await mockAcceptanceSignIn(context, account);
    await context.route(`${backend}/api/v1/**`, async route => {
      const path = new URL(route.request().url()).pathname;
      const headers = { "Access-Control-Allow-Origin": origin, "Access-Control-Allow-Headers": "Authorization",
        "Access-Control-Allow-Methods": "GET, OPTIONS", "Cache-Control": "no-store" };
      if (route.request().method() === "OPTIONS") return route.fulfill({ status: 204, headers });
      if (path === "/api/v1/profiles") return route.fulfill({ json: { items: [], total: 0, limit: 20, offset: 0 }, headers });
      assert.equal(path, "/api/v1/charts");
      const token = route.request().headers().authorization.split(" ")[1];
      const { sub } = JSON.parse(Buffer.from(token.split(".")[1], "base64url"));
      if (sub === account.id) {
        held.resolve();
        await release.promise;
        return route.abort();
      }
      assert.equal(sub, peer.id);
      return route.fulfill({ json: { items: [], limit: 12, offset: 0, next_offset: null }, headers });
    });
    const page = await context.newPage();
    await page.addInitScript(apiOrigin => {
      const original = window.fetch;
      window.fetch = function (input, init) {
        const url = new URL(String(input), location.origin);
        if (url.origin === apiOrigin && url.pathname === "/api/v1/charts") {
          init?.signal?.addEventListener("abort", () => { document.documentElement.dataset.historyRequestAborted = "true"; });
        }
        return original.call(this, input, init);
      };
    }, backend);
    await signInWithAcceptanceFixture(page, origin, "/user/history", account);
    await held.promise;
    const secondTab = await context.newPage();
    await mockAcceptanceSignIn(context, peer);
    await signInWithAcceptanceFixture(secondTab, origin, "/user/history", peer);
    await page.waitForFunction(() => document.documentElement.dataset.historyRequestAborted === "true");
    await page.getByRole("main").getByText("No saved charts in this view. Calculate a birth chart to save a snapshot.").waitFor();
    assert.equal(new URL(page.url()).pathname, "/user/history");
  } finally {
    release.resolve();
    await browser.close();
  }
});
