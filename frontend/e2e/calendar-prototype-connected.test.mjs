import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { chromium } from "playwright";

const web = "http://127.0.0.1:3201";
const api = "http://127.0.0.1:8426";
const output = process.env.KUNDALI_CALENDAR_OUTPUT;

test("Synthetic academic calendar, local transit placement and navigation", {
  skip: !output, timeout: 480000,
}, async () => {
  assert.match(output, /^D:[/\\]/i);
  const browser = await chromium.launch({ args: ["--no-proxy-server"] });
  try {
    const page = await browser.newPage({
      viewport: { width: 1440, height: 960 }, timezoneId: "UTC", reducedMotion: "reduce",
    });
    page.setDefaultTimeout(90000);
    const errors = [];
    let daily = 0, months = 0;
    page.on("pageerror", error => errors.push(error.name));
    await page.route("**/*", route => {
      const req = route.request();
      const { origin, pathname } = new URL(req.url());
      if (![api, web].includes(origin)) return route.abort();
      if (req.method() === "POST") {
        if (pathname.endsWith("/panchang/month")) months++;
        if (pathname.endsWith("/panchang")) daily++;
      }
      return route.continue();
    });
    await page.goto(web + "/login");
    await page.locator("#login-email").fill("tier1-viva-user@example.com");
    await page.locator("#login-password").fill(readFileSync(0, "utf8").trim());
    await page.locator("#login-password").press("Enter");
    await page.waitForURL(url => url.pathname === "/user");
    await page.locator('#workspace-navigation a[href="/user/panchang"]').click();
    const calendar = page.locator(".kt-workspace[lang]");
    const grid = calendar.locator(".kc-grid");
    const jump = calendar.locator('input[maxlength="10"]');
    const go = async date => { await jump.fill(date); await jump.press("Enter"); };
    const selected = grid.locator('button[aria-pressed=true]');
    const details = calendar.locator("article");
    await calendar.locator("dl").first().waitFor();
    assert.equal(months, 1);
    assert.equal(daily, 1);
    await go("2026-12-12");
    await grid.locator('button[aria-label^="2026-12-12"]').press("ArrowRight");
    await page.keyboard.press("Enter");
    await details.filter({ hasText: "Jupiter" }).waitFor();
    await calendar.getByText("2026-12-13 AD", { exact: false }).first().waitFor();
    assert.match(await selected.getAttribute("aria-label"), /Retrograde station/);
    await calendar.locator("dl").first().waitFor();
    const scans = months;
    const selects = calendar.locator("select");
    await selects.nth(0).selectOption("sun");
    await calendar.getByText(/No matching transits/).waitFor();
    await selects.nth(0).selectOption("");
    await selects.nth(1).selectOption("station_direct");
    assert.equal(await grid.locator("i").count(), 1);
    await selects.nth(1).selectOption("");
    assert.equal(months, scans);
    for (const lang of ["en", "ne"]) {
      if (lang === "ne") {
        await page.getByRole("button", { name: "नेपाली", exact: true }).click();
        await calendar.getByRole("button", { name: "BS", exact: true }).click();
        await details.filter({ hasText: "बृहस्पति" }).first().waitFor();
      }
      await calendar.locator("dl").first().waitFor();
      await page.evaluate(() => document.fonts.ready);
      for (const width of [1440, 1280, 820, 768, 640, 390, 320]) {
        await page.setViewportSize({ width, height: 960 });
        await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false, lang + width);
        assert.equal(await grid.evaluate(el => getComputedStyle(el).gridTemplateColumns.split(" ").length), 7);
        assert.equal(await grid.locator("button").first().evaluate(el => el.clientHeight >= 40), true);
        if (width === 1440 || width === 390) {
          const name = output + "/" + lang + "-" + width;
          const style = "nextjs-portal { display: none !important; }";
          await page.screenshot({ style, path: name + "-full.png", fullPage: true });
          await calendar.locator(":scope > div").first().screenshot({ style, path: name + ".png" });
        }
      }
      await page.setViewportSize({ width: 1440, height: 960 });
      await page.evaluate(() => { document.documentElement.style.zoom = "2"; });
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
      await page.evaluate(() => { document.documentElement.style.zoom = ""; });
    }
    await page.getByRole("button", { name: "EN", exact: true }).click();
    await calendar.getByRole("button", { name: "AD", exact: true }).click();
    await details.filter({ hasText: "Jupiter" }).waitFor();
    await selects.nth(2).selectOption({ label: "Synthetic Ashwini" });
    await details.locator("summary").first().click();
    const overlay = details.getByRole("button", { name: /Synthetic Ashwini/ }).first();
    await overlay.click({ timeout: 12000 });
    await details.locator("table").first().waitFor({ timeout: 12000 });
    await selects.nth(2).selectOption("");
    assert.equal(await details.locator("table").count(), 0);
    await go("2024-02-29");
    await grid.locator('button[aria-label^="2024-02-29"]').waitFor();
    await calendar.getByRole("button", { name: "Next month" }).click();
    await calendar.getByRole("button", { name: "Previous month" }).click();
    await go("2026-12-11");
    await details.filter({ hasText: "Saturn" }).waitFor();
    await calendar.locator("summary").first().click();
    await calendar.getByLabel("IANA time zone").fill("America/New_York");
    await calendar.getByRole("button", { name: "Apply location" }).click();
    await grid.locator('button[aria-label^="2026-12-10"][aria-label*="Saturn"]').click();
    await details.filter({ hasText: "Saturn" }).waitFor();
    assert.match(await details.filter({ hasText: "Saturn" }).innerText(), /19:30:04/);
    // Change the selection after a real daily request has left the browser.
    const pending = page.waitForRequest(req => req.method() === "POST" && req.url().endsWith("/panchang") &&
      req.postDataJSON().date === "2026-12-14");
    await go("2026-12-14");
    await pending;
    await go("2026-12-15");
    await calendar.locator(".kc-day dl").waitFor();
    assert.match(await selected.getAttribute("aria-label"), /^2026-12-15/);
    await calendar.getByText(/2026-12-15 AD.*America\/New_York/).first().waitFor();
    await go("2026-02-30");
    await calendar.getByRole("alert").first().waitFor();
    assert.equal(await calendar.locator("dl").count(), 0);
    await calendar.locator("summary").first().click();
    await calendar.getByLabel("IANA time zone").fill("Pacific/Apia");
    await calendar.getByRole("button", { name: "Apply location" }).click();
    await go("2011-12-30");
    await calendar.getByText(/civil date did not occur/).waitFor({ timeout: 15000 });
    assert.equal(await calendar.locator("dl").count(), 0);
    await calendar.getByRole("link", { name: /Alert preferences/ }).click();
    await page.locator('button[aria-pressed=true]').filter({ hasText: "Alert preferences" }).waitFor();
    assert.deepEqual(errors, []);
    console.log({ daily, months });
  } finally { await browser.close(); }
});
