import assert from "node:assert/strict";
import { mkdir, readFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { resolve } from "node:path";
import { test } from "node:test";
import { chromium, webkit } from "playwright";

const origin = process.env.KUNDALI_QUALITY_ORIGIN ?? "http://127.0.0.1:3183";
const artifact = process.env.KUNDALI_QUALITY_ARTIFACT;
const screenshots = process.env.KUNDALI_QUALITY_SCREENSHOTS;
const axePath = createRequire(import.meta.url).resolve("axe-core/axe.min.js");
if (screenshots) await mkdir(screenshots, { recursive: true });
const data = artifact ? JSON.parse(await readFile(artifact, "utf8")) : null;
const dictionaries = async (locale) => Promise.all(["admin", "calculation-quality"].map(async (name) =>
  JSON.parse(await readFile(new URL(`../src/i18n/${name}.${locale}.json`, import.meta.url), "utf8"))));
const cors = { "access-control-allow-origin": origin, "access-control-allow-headers": "Authorization, Content-Type" };
const syntheticUser = { id: "a40400a0-0000-4000-8000-000000000001", email: "quality-browser@example.test", role: "admin",
  language: "en", is_active: true, created_at: "2026-12-10T00:00:00Z" };

async function mockedPage(browser, role, run) {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, reducedMotion: "reduce" });
  const errors = [];
  const calls = [];
  const state = { condition: "current" };
  page.on("pageerror", (error) => errors.push(error.message));
  try {
    await page.route(/^https?:/, (route) => new URL(route.request().url()).origin === origin
      ? route.continue() : route.abort("blockedbyclient"));
    await page.route("**/api/auth/refresh", (route) => {
      if (!role) return route.fulfill({ json: { authenticated: false } });
      const exp = Math.floor(Date.now() / 1000) + 600;
      const token = `test.${Buffer.from(JSON.stringify({ sub: syntheticUser.id, role, exp })).toString("base64url")}.signature`;
      return route.fulfill({ json: { authenticated: true, access_token: token, expires_at: exp * 1000,
        user: { ...syntheticUser, role } } });
    });
    await page.route("**/api/v1/admin/**", async (route) => {
      const request = route.request();
      if (request.method() === "OPTIONS") return route.fulfill({ status: 204, headers: cors });
      assert.ok(request.headers().authorization?.startsWith("Bearer "));
      const url = new URL(request.url());
      calls.push(url.pathname);
      if (!url.pathname.endsWith("/calculation-quality")) {
        return route.fulfill({ headers: cors, json: { items: [], total: 0, offset: 0, limit: 1 } });
      }
      assert.equal(request.method(), "GET");
      assert.equal(url.search, "");
      if (state.condition === "forbidden") return route.fulfill({ status: 403, headers: cors, json: { detail: "Private fixture text" } });
      const hasReport = ["current", "stale"].includes(state.condition);
      return route.fulfill({ headers: { ...cors, "cache-control": "no-store" }, json: {
        status: state.condition, report: hasReport ? data.report : null,
        stale_reasons: state.condition === "stale" ? ["fixture", "ephemeris"] : [],
      } });
    });
    await page.goto(`${origin}/admin`, { waitUntil: "domcontentloaded" });
    await run(page, state, calls);
    assert.deepEqual(errors, []);
  } finally { await page.close(); }
}

for (const engine of [chromium, webkit]) {
  for (const locale of ["en", "ne"]) {
    test(`calculation quality ${engine.name()} ${locale}`, { skip: !data, timeout: 90_000 }, async () => {
      const browser = await engine.launch();
      try {
        const [admin, t] = await dictionaries(locale);
        await mockedPage(browser, "admin", async (page, state) => {
          if (locale === "ne") await page.getByRole("button", { name: "नेपाली", exact: true }).click();
          await page.getByRole("button", { name: admin.calculationQuality, exact: true }).press("Enter");
          await page.getByRole("heading", { name: t.overview, exact: true }).waitFor();
          assert.equal(await page.getByRole("status").filter({ hasText: t.loading }).count(), 0);
          const cases = data.report.evidence.cases.length;
          assert.match(await page.locator(".quality-highlights").innerText(), new RegExp(locale === "ne"
            ? String(cases).replace(/\d/g, (digit) => "०१२३४५६७८९"[Number(digit)]) : String(cases)));
          assert.equal(await page.locator(".quality-pending [data-status=unqualified]").count(), 2);

          const combo = page.getByRole("combobox", { name: t.evidenceClass });
          await combo.selectOption("independent");
          const casePicker = page.getByRole("combobox", { name: t.referenceCase });
          await casePicker.selectOption("jpl-de441-moon-2000-01-01");
          const measurements = page.getByRole("region", { name: t.caseMeasurements });
          await measurements.getByRole("rowheader", { name: new RegExp(t.metrics.horizons_moon) }).waitFor();
          await measurements.getByText(t.outcomes.passed, { exact: true }).waitFor();
          const numeric = page.getByRole("region", { name: t.numeric });
          await numeric.locator("meter").first().waitFor();
          const shot = (context) => screenshots && page.screenshot({
            path: resolve(screenshots, `${engine.name()}-${locale}-${context}.png`), fullPage: false,
          });
          await page.locator("h1").scrollIntoViewIfNeeded();
          await shot("desktop");
          await numeric.scrollIntoViewIfNeeded();
          await shot("independent-reference");

          const lunar = page.getByRole("button", { name: new RegExp(t.modules.lunar) });
          await lunar.press("Enter");
          assert.equal(await lunar.getAttribute("aria-pressed"), "true");
          await casePicker.selectOption("pada-bharani-exact-edge");
          await measurements.getByText(t.outcomes.failed, { exact: true }).waitFor();
          await measurements.getByText("1/2", { exact: true }).waitFor();
          await measurements.getByText("1/3", { exact: true }).waitFor();

          await page.getByRole("button", { name: new RegExp(t.modules.houses) }).click();
          await casePicker.selectOption("lagna-near-sign-edge");
          await measurements.getByText(t.outcomes.inconclusive, { exact: true }).waitFor();
          const provenance = page.locator("summary").filter({ hasText: t.provenance });
          await provenance.press("Enter");
          await page.getByRole("link", { name: "JPL Horizons DE441 Moon" }).waitFor();
          await provenance.press("Enter");

          const desktop = await page.evaluate(() => innerWidth);
          for (const width of [820, 390, 320]) {
            await page.setViewportSize({ width: Math.round(width * 1440 / desktop), height: 860 });
            await page.evaluate(() => document.fonts.ready);
            assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= Math.ceil(visualViewport.width) + 1),
              `viewport overflow at ${width}`);
          }
          await measurements.focus();
          assert.equal(await measurements.evaluate((node) => document.activeElement === node), true);
          await page.addScriptTag({ path: axePath });
          const violations = await page.evaluate(async () => (await window.axe.run(".calculation-quality", {
            runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21aa"] },
          })).violations.map(({ id, nodes }) => [id, nodes.map(({ target }) => target)]));
          assert.deepEqual(violations, []);
          await page.locator("h1").scrollIntoViewIfNeeded();
          await shot("mobile");

          const reload = page.getByRole("button", { name: t.refresh, exact: true });
          for (const condition of ["stale", "missing", "invalid", "unsupported_version"]) {
            state.condition = condition;
            await reload.press("Enter");
            await page.getByText(t.conditions[condition], { exact: true }).waitFor();
            assert.equal(await page.getByRole("heading", { name: t.overview, exact: true }).count(), condition === "stale" ? 1 : 0);
          }
          state.condition = "forbidden";
          await reload.press("Enter");
          await page.getByText(admin.forbidden, { exact: true }).waitFor();
          assert.equal(await page.getByText("Private fixture text").count(), 0);
        });
      } finally { await browser.close(); }
    });
  }
}

test("non-admin workspaces cannot initiate a calculation quality request", async () => {
  const browser = await chromium.launch();
  try {
    await mockedPage(browser, "astrologer", async (page, _state, calls) => {
      const [admin] = await dictionaries("en");
      await page.getByText(admin.forbidden, { exact: true }).waitFor();
      assert.equal(await page.getByRole("button", { name: admin.calculationQuality, exact: true }).count(), 0);
      assert.deepEqual(calls, []);
    });
  } finally { await browser.close(); }
});
