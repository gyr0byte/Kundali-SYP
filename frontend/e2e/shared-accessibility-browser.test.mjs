import assert from "node:assert/strict";
import { mkdir, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { join } from "node:path";
import { test } from "node:test";
import { chromium } from "playwright";

const origin = process.env.KUNDALI_ACCESSIBILITY_ORIGIN ?? "http://127.0.0.1:3191";
const evidence = process.env.KUNDALI_ACCESSIBILITY_EVIDENCE;
const screenshots = process.env.KUNDALI_ACCESSIBILITY_SCREENSHOTS;
const baseline = process.env.KUNDALI_ACCESSIBILITY_BASELINE === "1";
const axePath = createRequire(import.meta.url).resolve("axe-core/axe.min.js");
const routes = [
  ["/"], ["/login"], ["/register"], ["/user", "user"], ["/user/assistant", "user"],
  ["/user/reviews", "user"], ["/user/transits", "user"], ["/user/notifications", "user"],
  ["/astrologer", "astrologer"], ["/admin", "admin"], ["/privacy", "user"], ["/account-deleted"],
];
const screenshotWidths = {
  "/": { en: 1440, ne: 375 }, "/login": { en: 1440, ne: 320 }, "/register": { ne: 375 },
  "/user": { en: 1440, ne: 320 }, "/user/assistant": { ne: 375 }, "/user/reviews": { en: 375 },
  "/user/transits": { en: 1440 }, "/user/notifications": { ne: 375 }, "/astrologer": { en: 1440 },
  "/admin": { en: 1440, ne: 320 }, "/privacy": { en: 1440, ne: 375 }, "/account-deleted": { ne: 375 },
};

const id = "11111111-1111-4111-8111-111111111111";
const stamp = "2026-01-01T00:00:00Z";
const account = { id, email: `${"longsyntheticaccount".repeat(5)}@example.test`, language: "en", is_active: true, created_at: stamp };
const endpoints = new Set([
  "profiles", "reviews", "review/queue", "admin/users", "admin/astrologers", "admin/audit",
  "alerts/notifications", "alerts/subscriptions", "transits/positions",
]);
const poses = ["sun", "moon", "mars", "mercury", "jupiter", "venus", "saturn", "rahu", "ketu"];

async function mockBrowser(context, role, requests) {
  await context.route(/^https?:/, async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.origin === origin && url.pathname === "/api/auth/refresh") {
      if (!role) return route.fulfill({ json: { authenticated: false } });
      const exp = Math.floor(Date.now() / 1000) + 600;
      const token = `test.${Buffer.from(JSON.stringify({ sub: id, role, exp })).toString("base64url")}.signature`;
      return route.fulfill({ json: { authenticated: true, access_token: token, expires_at: exp * 1000, user: { ...account, role } } });
    }
    if (url.origin === "http://localhost:8000" && url.pathname.startsWith("/api/v1/")) {
      const endpoint = url.pathname.slice("/api/v1/".length);
      requests.push({ endpoint, method: request.method() });
      if (request.method() !== "GET" || !endpoints.has(endpoint)) return route.abort("blockedbyclient");
      if (endpoint === "transits/positions") {
        return route.fulfill({ json: {
          settings: { ayanamsha: "lahiri", node_type: "mean" }, at_utc: stamp, julian_day: 2461041.5,
          engine_version: "fixture", ephemeris_source: "swieph",
          positions: poses.map((body, index) => ({
            body, longitude: index * 30 + 15, sign_index: index, speed: 1, motion: "direct", ephemeris_source: "swieph",
          })),
        } });
      }
      const items = endpoint === "admin/users" ? [{ ...account, role }] : [];
      return route.fulfill({ json: { items, total: items.length, limit: Number(url.searchParams.get("limit") ?? 20), offset: 0 } });
    }
    return url.origin === origin && !url.pathname.startsWith("/api/") ? route.continue() : route.abort("blockedbyclient");
  });
}

async function inspect(page) {
  return page.evaluate(() => {
    const main = document.querySelector("main");
    const inheritedLanguage = main?.closest("[lang]")?.lang;
    const outliers = [...document.querySelectorAll("main :is(a,button,input,select,textarea), header :is(a,button,summary)")]
      .filter((element) => {
        const rect = element.getBoundingClientRect();
        return rect.width > 1 && rect.height > 1 && (rect.left < -1 || rect.right > innerWidth + 1);
      }).map((element) => [element.tagName, (element.innerText || element.id).trim().slice(0, 65)]);
    return { width: innerWidth, scrollWidth: document.documentElement.scrollWidth, language: document.documentElement.lang, inheritedLanguage, outliers };
  });
}

async function renderedFonts(page, context, selector) {
  const devtools = await context.newCDPSession(page);
  try {
    await devtools.send("DOM.enable");
    await devtools.send("CSS.enable");
    const { root } = await devtools.send("DOM.getDocument");
    const { nodeId } = await devtools.send("DOM.querySelector", { nodeId: root.nodeId, selector });
    const { fonts } = await devtools.send("CSS.getPlatformFontsForNode", { nodeId });
    return fonts.filter(({ glyphCount }) => glyphCount > 0);
  } finally {
    await devtools.detach();
  }
}

test("shared bilingual accessibility and reflow across implemented routes", { timeout: 240_000 }, async () => {
  if (evidence) await mkdir(evidence, { recursive: true });
  if (screenshots) await mkdir(screenshots, { recursive: true });
  const browser = await chromium.launch({ channel: "chromium", args: ["--disable-crash-reporter"] });
  const report = [];
  try {
    for (const [route, role] of routes) {
      const context = await browser.newContext({ reducedMotion: "reduce", serviceWorkers: "block" });
      try {
        const requests = [];
        const errors = [];
        await mockBrowser(context, role, requests);
        const page = await context.newPage();
        page.on("pageerror", (error) => errors.push(error.message));
        page.on("console", (message) => { if (message.type() === "error") errors.push(message.text()); });
        for (const locale of ["en", "ne"]) {
          const queryLocale = ["/", "/privacy", "/account-deleted"].includes(route);
          await page.setViewportSize({ width: 1440, height: 900 });
          await page.goto(`${origin}${route}${queryLocale ? `?lang=${locale}` : ""}`, { waitUntil: "commit" });
          await page.getByRole("heading", { level: 1 }).waitFor();
          if (role) await page.locator(route === "/privacy" ? 'header a[href="/user"]' : "header summary").waitFor();
          if (!queryLocale && locale === "ne") await page.getByRole("button", { name: "नेपाली", exact: true }).click();
          await page.waitForFunction((language) => document.querySelector("main")?.closest("[lang]")?.lang === language, locale);
          const entry = { route, locale, viewports: [], violations: [], incomplete: [] };
          const name = route === "/" ? "landing" : route.slice(1).replaceAll("/", "-");
          for (const width of [1440, 768, 375, 320]) {
            await page.setViewportSize({ width, height: width <= 375 ? 812 : 900 });
            await page.evaluate(async () => {
              await document.fonts.ready;
              // Let Chromium finish applying the resized viewport and painting the new layout.
              await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
            });
            entry.viewports.push(await inspect(page));
            if (screenshots && screenshotWidths[route]?.[locale] === width) {
              await page.screenshot({ path: join(screenshots, `${name}-${locale}-${width}.png`) });
            }
          }
          await page.addScriptTag({ path: axePath });
          const results = await page.evaluate(() => window.axe.run({ runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] } }));
          const nodes = (rules) => rules.map(({ id, nodes }) => ({ id, nodes: nodes.map(({ target, failureSummary }) => ({ target, failureSummary })) }));
          entry.violations = nodes(results.violations);
          entry.incomplete = nodes(results.incomplete);
          if (locale === "ne" && ["/", "/login"].includes(route)) entry.fonts = await renderedFonts(page, context, "main h1");
          await page.evaluate(() => {
            document.body.tabIndex = -1;
            document.body.focus();
            document.body.removeAttribute("tabindex");
          });
          await page.keyboard.press("Tab");
          entry.firstTab = await page.evaluate(() => ({ text: document.activeElement?.textContent?.trim(), href: document.activeElement?.getAttribute("href") }));
          if (entry.firstTab.href?.startsWith("#")) {
            await page.keyboard.press("Enter");
            entry.skipFocused = await page.evaluate(() => document.activeElement?.id);
          }
          if (route === "/login" && locale === "en") {
            const language = page.getByRole("button", { name: "EN", exact: true });
            await page.keyboard.press("Shift+Tab");
            await page.keyboard.press("Shift+Tab");
            await language.and(page.locator(":focus-visible")).waitFor();
            entry.languageFocus = await language.evaluate((element) => ({
              outline: getComputedStyle(element).outlineColor,
              width: getComputedStyle(element).outlineWidth,
              offset: getComputedStyle(element).outlineOffset,
              parentOverflow: getComputedStyle(element.parentElement).overflow,
            }));
            if (screenshots) await page.screenshot({ path: join(screenshots, "login-en-320-language-focus.png") });
          }
          report.push(entry);
        }
        report.push({ route, requests, errors });
      } finally {
        await context.close();
      }
    }
  } finally {
    await browser.close();
    if (evidence) await writeFile(join(evidence, baseline ? "baseline.json" : "verified.json"), `${JSON.stringify(report, null, 2)}\n`);
  }
  if (baseline) return;
  for (const entry of report) {
    const context = `${entry.route} ${entry.locale ?? ""}`;
    if (!entry.locale) {
      assert.deepEqual(entry.errors, [], `${context} browser errors`);
      continue;
    }
    for (const view of entry.viewports) {
      assert.equal(view.language, entry.locale, `${context} document language`);
      assert.ok(view.scrollWidth <= view.width, `${context} overflows at ${view.width}px`);
      assert.deepEqual(view.outliers, [], `${context} controls extend past ${view.width}px`);
    }
    if (entry.fonts) assert.ok(entry.fonts.some(({ familyName, isCustomFont }) => isCustomFont && familyName === "Noto Sans Devanagari"), `${context} uses bundled Devanagari glyphs`);
    if (entry.languageFocus) {
      assert.deepEqual(entry.languageFocus, { outline: "rgb(184, 93, 10)", width: "2px", offset: "2px", parentOverflow: "visible" });
    }
    assert.deepEqual(entry.violations, [], `${context} axe violations`);
    if (entry.route !== "/account-deleted") {
      assert.ok(entry.firstTab.href?.startsWith("#"), `${context} first Tab skips the shell`);
      assert.equal(entry.skipFocused, entry.firstTab.href.slice(1), `${context} skip focus`);
    }
  }
});
