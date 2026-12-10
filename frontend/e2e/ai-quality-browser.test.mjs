import assert from "node:assert/strict";
import { mkdir, readFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { resolve } from "node:path";
import { test } from "node:test";
import { chromium, webkit } from "playwright";

const origin = process.env.KUNDALI_AI_QUALITY_ORIGIN ?? "http://127.0.0.1:3184";
const artifact = process.env.KUNDALI_AI_QUALITY_ARTIFACT;
const screenshots = process.env.KUNDALI_AI_QUALITY_SCREENSHOTS;
const axe = createRequire(import.meta.url).resolve("axe-core/axe.min.js");
const payload = artifact ? JSON.parse(await readFile(artifact, "utf8")) : null;
const cors = { "access-control-allow-origin": origin, "access-control-allow-headers": "Authorization, Content-Type" };
const syntheticUser = {
  id: "a40400a0-0000-4000-8000-000000000001", email: "ai-quality-browser@example.test",
  role: "admin", language: "en", is_active: true, created_at: "2026-12-10T00:00:00Z",
};
if (screenshots) await mkdir(screenshots, { recursive: true });

for (const engine of [chromium, webkit]) {
  for (const locale of ["en", "ne"]) {
    test(`AI quality ${engine.name()} ${locale}`, { skip: !payload, timeout: 75_000 }, async () => {
      const [admin, t] = await Promise.all(["admin", "ai-quality"].map(async (name) =>
        JSON.parse(await readFile(new URL(`../src/i18n/${name}.${locale}.json`, import.meta.url), "utf8"))));
      const browser = await engine.launch();
      try {
        const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, reducedMotion: "reduce" });
        const errors = [];
        const calls = [];
        let status = "current";
        page.on("pageerror", (error) => errors.push(error.message));
        await page.route(/^https?:/, (route) => new URL(route.request().url()).origin === origin
          ? route.continue() : route.abort("blockedbyclient"));
        await page.route("**/api/auth/refresh", (route) => {
          const exp = Math.floor(Date.now() / 1000) + 600;
          const token = `test.${Buffer.from(JSON.stringify({ sub: syntheticUser.id, role: "admin", exp })).toString("base64url")}.signature`;
          return route.fulfill({ json: { authenticated: true, access_token: token, expires_at: exp * 1000, user: syntheticUser } });
        });
        await page.route("**/api/v1/admin/**", async (route) => {
          if (route.request().method() === "OPTIONS") return route.fulfill({ status: 204, headers: cors });
          const url = new URL(route.request().url());
          if (!url.pathname.endsWith("/ai-quality")) {
            return route.fulfill({ headers: cors, json: { items: [], total: 0, offset: 0, limit: 1 } });
          }
          assert.equal(route.request().method(), "GET");
          assert.equal(url.search, "");
          assert.ok(route.request().headers().authorization?.startsWith("Bearer "));
          calls.push(status);
          if (status === "forbidden") return route.fulfill({ status: 403, headers: cors, json: { detail: "private backend detail" } });
          return route.fulfill({ headers: { ...cors, "cache-control": "no-store" }, json: {
            status, report: ["current", "stale"].includes(status) ? payload.report : null,
            stale_reasons: status === "stale" ? ["engine", "code"] : [],
          } });
        });
        const capture = (name) => screenshots && page.screenshot({
          path: resolve(screenshots, `${engine.name()}-${locale}-${name}.png`),
        });
        await page.goto(`${origin}/admin`, { waitUntil: "domcontentloaded" });
        await page.getByRole("button", { name: "AI quality", exact: true }).waitFor();
        if (locale === "ne") await page.getByRole("button", { name: "नेपाली", exact: true }).click();
        await page.getByRole("button", { name: admin.aiQuality, exact: true }).press("Enter");
        const overview = page.getByRole("heading", { name: t.overview, exact: true });
        await overview.waitFor();
        await page.getByRole("status").filter({ hasText: t.states.current }).waitFor();
        const scrollRegion = (name) => page.getByRole("region", { name, exact: true })
          .and(page.locator(".quality-table-wrap"));
        const language = scrollRegion(t.languageComparison);
        const mixed = language.getByRole("row").filter({ hasText: t.languages.mixed });
        const summary = payload.report.languages.find((g) => g.partition === "held-out" && g.input_language === "mixed");
        const meters = await mixed.locator("meter").evaluateAll((nodes) => nodes.map((m) => [m.value, m.max]));
        assert.deepEqual(meters[1], [summary.metrics.disposition.numerator, summary.requests]);
        await page.getByRole("combobox", { name: t.partition }).selectOption("development");
        await language.getByRole("table", { name: t.partitions.development }).waitFor();
        await page.getByRole("combobox", { name: t.partition }).selectOption("held-out");
        await page.locator("h1").scrollIntoViewIfNeeded();
        await page.evaluate(() => document.fonts.ready);
        await capture("desktop");

        const inspect = page.locator("summary").filter({ hasText: t.inspect });
        await inspect.press("Enter");
        const failures = scrollRegion(t.failureInspection);
        await page.getByRole("combobox", { name: t.input, exact: true }).selectOption("mixed");
        const expected = payload.report.failures.filter((f) => f.input_language === "mixed").length;
        assert.equal(await failures.getByRole("rowheader").count(), expected);
        await inspect.press("Enter");
        const provenance = page.locator("summary").filter({ hasText: t.provenance });
        await provenance.press("Enter");
        await page.getByText(payload.report.identity.code, { exact: true }).waitFor();
        await provenance.press("Enter");

        const desktop = await page.evaluate(() => innerWidth);
        for (const width of [820, 390, 320]) {
          await page.setViewportSize({ width: Math.round(width * 1440 / desktop), height: 860 });
          assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= Math.ceil(visualViewport.width) + 1),
            `page overflows at ${width}px`);
        }
        await language.focus();
        assert.ok(await language.evaluate((node) => document.activeElement === node));
        await page.addScriptTag({ path: axe });
        const violations = await page.evaluate(async () => (await window.axe.run(".ai-quality", {
          runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21aa"] },
        })).violations.map(({ id, nodes }) => [id, nodes.map(({ target }) => target)]));
        assert.deepEqual(violations, []);
        await page.locator("h1").scrollIntoViewIfNeeded();
        await capture("mobile");

        const refresh = page.getByRole("button", { name: t.refresh, exact: true });
        for (const next of ["stale", "missing", "invalid", "unsupported_version"]) {
          status = next;
          await refresh.press("Enter");
          await page.getByRole("status").filter({ hasText: t.states[next] }).waitFor();
          assert.equal(await overview.count(), next === "stale" ? 1 : 0);
        }
        status = "forbidden";
        await refresh.press("Enter");
        await page.getByText(admin.forbidden, { exact: true }).waitFor();
        assert.equal(await page.getByText("private backend detail").count(), 0);
        assert.deepEqual(calls, ["current", "stale", "missing", "invalid", "unsupported_version", "forbidden"]);
        assert.deepEqual(errors, []);
      } finally {
        await browser.close();
      }
    });
  }
}
