import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { chromium } from "playwright";

// Opt in only for the provisioned synthetic -Prototype account. Supply its password on stdin.
const web = "http://127.0.0.1:3201";
const api = "http://127.0.0.1:8426";
const enabled = process.env.KUNDALI_YOGA_PROTOTYPE === "true";

test("D1 Yoga evidence on the local academic prototype", { skip: !enabled, timeout: 360000 }, async () => {
  const password = readFileSync(0, "utf8").trim();
  assert.ok(password);
  const browser = await chromium.launch({ args: ["--no-proxy-server"] });
  try {
    const context = await browser.newContext({ reducedMotion: "reduce" });
    await context.route("**/*", route => [web, api].includes(new URL(route.request().url()).origin)
      ? route.continue() : route.abort());
    const page = await context.newPage();
    page.setDefaultTimeout(90000);
    const errors = [];
    page.on("pageerror", e => errors.push(e.name));
    await page.goto(web + "/login?redirect=%2Fuser");
    await page.locator("#login-email").fill("tier1-viva-user@example.com");
    await page.locator("#login-password").fill(password);
    await page.locator("form button[type=submit]").click();
    await page.waitForURL(url => url.pathname === "/user");
    for (const lang of ["en", "ne"]) {
      const { userWorkspace } = JSON.parse(readFileSync(`src/i18n/${lang}.json`));
      const t = JSON.parse(readFileSync(`src/i18n/natal-yogas.${lang}.json`));
      await page.goto(web + "/user?lang=" + lang);
      await page.locator("#active-profile-select").selectOption({ label: "Synthetic Ashwini" });
      const calc = page.waitForResponse(r => r.request().method() === "POST" && r.url().endsWith("/chart"));
      await page.getByRole("button", { name: userWorkspace.calculateChart, exact: true }).click();
      const response = await calc;
      assert.equal(response.status(), 200);
      const endpoint = api + response.headers().location + "/yogas";
      const pending = page.waitForResponse(r => r.request().method() === "GET" && r.url() === endpoint);
      const panel = page.locator("details").filter({ has: page.locator("summary", { hasText: t.title }) });
      await panel.locator("summary").press("Enter");
      const report = await pending;
      assert.equal(report.status(), 200);
      assert.equal(report.headers()["cache-control"], "no-store");
      await panel.getByText("manglik-lagna-v1", { exact: true }).waitFor();
      const data = await report.json();
      assert.equal(data.results.length, 8);
      assert.equal(data.manglik.evidence[1].planet, "Mars");
      const mars = panel.locator("[data-manglik]");
      await mars.getByText(t.manglik.name, { exact: true }).waitFor();
      await mars.getByText(t.note, { exact: true }).waitFor();
      await mars.getByText(data.manglik.rule.source, { exact: true }).waitFor();
      for (const row of data.results) {
        const section = panel.locator("section").filter({ hasText: t[row.rule.id].name });
        await section.getByText(t[row.status], { exact: true }).waitFor();
        await section.getByText(row.rule.source, { exact: true }).waitFor();
        assert.equal(row.evidence.length, 2);
        for (const fact of row.evidence) await section.getByText(fact.fact_id, { exact: true }).waitFor();
      }
      for (const width of [1440, 1280, 820, 768, 640, 390, 320]) {
        await page.setViewportSize({ width, height: 900 });
        await page.evaluate(() => document.fonts.ready.then(() => true));
        assert.ok(await panel.evaluate(el => el.scrollWidth <= el.clientWidth &&
          el.getBoundingClientRect().right <= innerWidth + 1), lang + " " + width);
      }
      await panel.locator("summary").press("Enter");
    }
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
});
