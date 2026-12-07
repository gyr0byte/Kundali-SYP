import assert from "node:assert/strict";
import { mkdtemp, mkdir, readFile, rm, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { join } from "node:path";
import { tmpdir } from "node:os";
import { test } from "node:test";
import { chromium } from "playwright";

const origin = process.env.KUNDALI_WORKSPACE_ORIGIN ?? "http://127.0.0.1:3193";
const evidence = process.env.KUNDALI_WORKSPACE_EVIDENCE;
const shots = process.env.KUNDALI_WORKSPACE_SCREENSHOTS;
const phase = process.env.KUNDALI_WORKSPACE_BASELINE === "1" ? "before" : "after";
const axePath = createRequire(import.meta.url).resolve("axe-core/axe.min.js");
const id = "11111111-1111-4111-8111-111111111111";
const stamp = "2026-01-01T00:00:00Z";
const profiles = ["Family chart recorded at the north observatory, first notebook", "Family chart recorded at the north observatory, second notebook", "परिवारको जन्म विवरण राखिएको पुरानो पात्रोको दोस्रो प्रतिलिपि"].map((label, index) => ({
  id: `11111111-1111-4111-8111-11111111111${index + 2}`, owner_id: id, label,
  input_calendar: "AD", entered_date: "2015-05-15", date_ad: "2015-05-15", time_local: "14:30:00", time_certainty: "exact",
  bs_conversion_status: "resolved", place_name: "Fixture Kathmandu", latitude: 27.7, longitude: 85.3,
  timezone: "Asia/Kathmandu", created_at: stamp, updated_at: stamp,
}));

async function fixtures(context, getProfiles, waitForSession = Promise.resolve()) {
  await context.route(/^https?:/, async route => {
    const url = new URL(route.request().url());
    if (url.origin === origin && url.pathname === "/api/auth/refresh") {
      await waitForSession;
      const exp = Math.floor(Date.now() / 1000) + 600;
      const token = `test.${Buffer.from(JSON.stringify({ sub: id, role: "user", exp })).toString("base64url")}.signature`;
      return route.fulfill({ json: { authenticated: true, access_token: token, expires_at: exp * 1000,
        user: { id, role: "user", language: "en", email: "fixture@example.test", is_active: true, created_at: stamp } } });
    }
    if (url.origin === "http://localhost:8000" && route.request().method() === "GET") {
      if (url.pathname === "/api/v1/transits/positions") {
        const settings = { ayanamsha: "lahiri", node_type: "mean" };
        const positions = ["sun", "moon", "mars", "mercury", "jupiter", "venus", "saturn", "rahu", "ketu"].map((body, index) => ({
          body, longitude: index * 30 + 15, sign_index: index, speed: index === 0 ? 0 : 1,
          motion: index === 0 ? "stationary" : "direct", ephemeris_source: "swieph",
        }));
        return route.fulfill({ json: { settings, positions, at_utc: stamp, julian_day: 2461041.5, engine_version: "fixture", ephemeris_source: "swieph" } });
      }
      if (["/api/v1/profiles", "/api/v1/reviews", "/api/v1/alerts/notifications"].includes(url.pathname)) {
        const items = url.pathname.endsWith("/profiles") ? getProfiles() : [];
        return route.fulfill({ json: { items, total: items.length, limit: Number(url.searchParams.get("limit") ?? 20), offset: 0 } });
      }
    }
    return url.origin === origin && !url.pathname.startsWith("/api/") ? route.continue() : route.abort();
  });
}

async function paint(page) {
  await page.evaluate(async () => {
    await document.fonts.ready;
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  });
}

async function capture(page, name, nativeZoom = false) {
  if (!shots) return;
  await mkdir(join(shots, phase), { recursive: true });
  const path = join(shots, phase, `${name}.png`);
  if (!nativeZoom) {
    await page.screenshot({ path, fullPage: true });
    return;
  }
  const client = await page.context().newCDPSession(page);
  try {
    const { data } = await client.send("Page.captureScreenshot", { format: "png", captureBeyondViewport: false });
    await writeFile(path, Buffer.from(data, "base64"));
  } finally { await client.detach(); }
}

test("workspace reflow, headings, native controls and history", { timeout: 110_000 }, async () => {
  const browser = await chromium.launch({ channel: "chromium" });
  try {
    for (const [language, locale] of [["EN", "en-US"], ["नेपाली", "ne-NP"]]) {
      const transit = JSON.parse(await readFile(new URL(`../src/i18n/transit.${locale.slice(0, 2)}.json`, import.meta.url), "utf8"));
      const context = await browser.newContext({ locale, reducedMotion: "reduce" });
      await fixtures(context, () => profiles);
      const page = await context.newPage();
      const errors = [];
      page.on("pageerror", error => errors.push(error.message));
      page.on("console", message => { if (message.type() === "error") errors.push(message.text()); });
      await page.goto(`${origin}/user`);
      const select = page.locator("#active-profile-select");
      await select.waitFor();
      await page.getByRole("button", { name: language, exact: true }).click();
      await select.selectOption(profiles[0].id);
      await select.press("ArrowDown");
      const selected = profiles[1];
      assert.equal(await select.inputValue(), selected.id);
      for (const width of [1440, 768, 375, 320]) {
        await page.setViewportSize({ width, height: 820 });
        await paint(page);
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
        if (phase === "after") assert.equal(await page.getByText(selected.label, { exact: true }).filter({ visible: true }).count(), 1);
      }
      await select.press("ArrowDown");
      assert.equal(await select.inputValue(), profiles[2].id);
      if (phase === "after") assert.equal(await page.getByText(profiles[2].label, { exact: true }).filter({ visible: true }).count(), 1);
      if (locale === "en-US") await select.press("ArrowUp");
      const chosen = await select.inputValue();
      await capture(page, `profile-${locale}`);
      await page.locator('button[aria-controls="workspace-navigation"]').click();
      await page.locator('nav a[href="/user/reviews"]').click();
      await page.waitForURL("**/user/reviews");
      const main = page.getByRole("main");
      await main.getByRole("heading", { level: 2 }).waitFor();
      if (phase === "after") assert.notEqual(await main.getByRole("heading", { level: 1 }).innerText(), await main.getByRole("heading", { level: 2 }).innerText());
      await capture(page, `reviews-${locale}`);
      await page.goBack();
      await select.waitFor();
      assert.equal(await select.inputValue(), chosen);
      await page.goForward();
      await page.waitForURL("**/user/reviews");
      await page.locator('button[aria-controls="workspace-navigation"]').click();
      await page.locator('nav a[href="/user/transits"]').click();
      const dateTime = page.locator('input[name="evaluated-at"]');
      await dateTime.waitFor();
      if (phase === "after") assert.match(await dateTime.getAttribute("aria-describedby"), /format/);
      await page.getByRole("table", { name: transit.positions }).waitFor();
      await paint(page);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      if (phase === "after") {
        const motion = page.getByText(transit.motions.stationary, { exact: true });
        assert.equal(await motion.evaluate(span => getComputedStyle(span).whiteSpace), "nowrap");
        const positionRow = motion.locator("xpath=ancestor::tr");
        assert.equal(await positionRow.evaluate(row => getComputedStyle(row).display), "grid");
        assert.equal(await positionRow.getByRole("rowheader").count(), 1);
      }
      await capture(page, `transit-${locale}`);
      if (phase === "after") {
        await page.addScriptTag({ path: axePath });
        const violations = await page.evaluate(async () => (await window.axe.run({ runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] })).violations.map(rule => rule.id));
        assert.deepEqual(violations, []);
        await page.getByRole("button", { name: transit.upcoming, exact: true }).click();
        const start = page.locator('input[name="start"]');
        await start.click({ position: { x: 18, y: 20 } });
        await page.keyboard.press("1");
        assert.equal(await start.inputValue(), "");
        assert.equal(await start.evaluate(input => input.validity.badInput), true);
        await page.getByRole("button", { name: transit.search }).click();
        await page.getByRole("alert").filter({ hasText: transit.invalidRange }).waitFor();
        await page.locator('button[aria-controls="workspace-navigation"]').click();
        assert.equal(await page.locator('nav a[href="/user/transits"]').getAttribute("aria-current"), "page");
        await page.locator('nav a[href="/user/notifications"]').click();
        await page.waitForURL("**/user/notifications");
        await page.locator('button[aria-controls="workspace-navigation"]').click();
        assert.equal(await page.locator('nav a[href="/user/notifications"]').getAttribute("aria-current"), "page");
        await page.locator('nav a[href="/user/assistant"]').click();
        await page.waitForURL("**/user/assistant");
        await page.locator("header summary").click();
        await page.locator('header a[href^="/privacy"]').click();
        await page.waitForURL(url => url.pathname === "/privacy" && url.searchParams.get("lang") === locale.slice(0, 2));
      }
      assert.deepEqual(errors, []);
      await context.close();
    }
  } finally { await browser.close(); }
});

test("native 200% zoom of the held workspace session transition", { timeout: 60_000 }, async () => {
  const directory = await mkdtemp(join(tmpdir(), "kundali-workspace-"));
  try {
    const context = await chromium.launchPersistentContext(directory, { channel: "chromium", headless: true, viewport: null,
      args: ["--window-size=660,900", "--force-device-scale-factor=1"] });
    const session = Promise.withResolvers();
    try {
      const settings = await context.newPage();
      await settings.goto("chrome://settings/appearance");
      await settings.waitForFunction(() => window.chrome?.settingsPrivate);
      await settings.evaluate(() => new Promise(resolve => window.chrome.settingsPrivate.setDefaultZoom(2, resolve)));
      let rows = [];
      await fixtures(context, () => rows, session.promise);
      await context.addInitScript(() => {
        window.footerShifts = [];
        new PerformanceObserver(list => {
          for (const entry of list.getEntries()) if (!entry.hadRecentInput && entry.sources.some(source => source.node?.closest("footer"))) window.footerShifts.push(entry.value);
        }).observe({ type: "layout-shift", buffered: true });
      });
      const page = await context.newPage();
      await page.goto(`${origin}/user`, { waitUntil: "commit" });
      await page.getByRole("heading", { level: 1 }).waitFor();
      await paint(page);
      await page.evaluate(() => { window.footerShifts.length = 0; });
      const measure = () => page.evaluate(() => ({ y: document.querySelector("footer").getBoundingClientRect().top,
        width: innerWidth, dpr: devicePixelRatio, scrollWidth: document.documentElement.scrollWidth }));
      const pending = await measure();
      await capture(page, "loading-200", true);
      session.resolve();
      await page.locator("header summary").waitFor();
      await page.getByRole("heading", { level: 2 }).waitFor();
      await paint(page);
      const settled = await measure();
      await capture(page, "empty-200", true);
      const shifts = await page.evaluate(() => window.footerShifts);
      if (evidence) {
        await mkdir(evidence, { recursive: true });
        await writeFile(join(evidence, `footer-${phase}.json`), JSON.stringify({ pending, settled, shifts }, null, 2));
      }
      assert.equal(settled.dpr, 2);
      assert.ok(settled.scrollWidth <= settled.width);
      if (phase === "after") {
        assert.equal(shifts.reduce((sum, value) => sum + value, 0), 0);
        assert.ok(pending.y >= await page.evaluate(() => innerHeight), "Loading card keeps footer outside the narrow zoom viewport");
      }

      rows = profiles;
      await page.goto(`${origin}/user`);
      const select = page.locator("#active-profile-select");
      await select.selectOption(profiles[2].id);
      await page.getByRole("button", { name: "नेपाली", exact: true }).click();
      await paint(page);
      if (phase === "after") assert.equal(await page.getByText(profiles[2].label, { exact: true }).filter({ visible: true }).count(), 1);
      await select.scrollIntoViewIfNeeded();
      await capture(page, "profile-200", true);
      await page.locator('button[aria-controls="workspace-navigation"]').click();
      await page.locator('nav a[href="/user/transits"]').click();
      const date = page.locator('input[name="evaluated-at"]');
      await date.waitFor();
      await paint(page);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      if (phase === "after") assert.match(await date.getAttribute("aria-describedby"), /format/);
      await date.scrollIntoViewIfNeeded();
      await capture(page, "transit-200", true);
    } finally { session.resolve(); await context.close(); }
  } finally { await rm(directory, { recursive: true, force: true }); }
});
