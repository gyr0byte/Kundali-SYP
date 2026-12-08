import assert from "node:assert/strict";
import { mkdir, mkdtemp, rm } from "node:fs/promises";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import path from "node:path";
import { test } from "node:test";
import { chromium } from "playwright";

const origin = process.env.KUNDALI_ACCEPTANCE_ORIGIN ?? "http://127.0.0.1:3196";
const screenshots = process.env.KUNDALI_ACCOUNT_SCREENSHOTS;
const zoomExtension = process.env.KUNDALI_ACCOUNT_ZOOM_EXTENSION;
const axePath = createRequire(import.meta.url).resolve("axe-core/axe.min.js");
const widths = [1440, 1280, 820, 768, 390, 320];
const languages = ["en", "ne"];
const pages = ["login", "register"];
if (screenshots) await mkdir(screenshots, { recursive: true });

async function openForm(page, route, locale) {
  await page.goto(`${origin}/${route}?lang=${locale}`);
  const email = page.locator("main form input[name=email]");
  await email.waitFor();
  await page.waitForFunction(language => document.documentElement.lang === language, locale);
  assert.equal(await email.getAttribute("type"), "email");
  assert.equal(await email.getAttribute("autocomplete"), "username");
  const password = page.locator("main form input[name=password]");
  assert.equal(await password.getAttribute("autocomplete"), route === "register" ? "new-password" : "current-password");
}

async function noHorizontalOverflow(page) {
  await page.evaluate(() => document.fonts.ready);
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
}

test("account forms are branded, bilingual and accessible across supported widths", { timeout: 90_000 }, async () => {
  const browser = await chromium.launch();
  try {
    const context = await browser.newContext({ reducedMotion: "reduce" });
    await context.route("**/api/auth/refresh", route => route.fulfill({ json: { authenticated: false } }));
    const page = await context.newPage();
    for (const route of pages) {
      for (const locale of languages) {
        await openForm(page, route, locale);
        for (const width of widths) {
          await page.setViewportSize({ width, height: width < 768 ? 812 : 900 });
          await noHorizontalOverflow(page);
          if (width === 320) {
            await page.addScriptTag({ path: axePath });
            const violations = await page.evaluate(async () => (await window.axe.run({
              runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"],
            })).violations.map(({ id, nodes }) => ({ id, nodes: nodes.map(({ target }) => target) })));
            assert.deepEqual(violations, [], `${route} ${locale}`);
          }
          if (screenshots && [1440, 390].includes(width)) {
            await page.screenshot({ path: path.join(screenshots, `${route}-${locale}-${width}.png`), fullPage: true });
          }
        }
      }
    }
  } finally {
    await browser.close();
  }
});

test("registration reflows at actual Chromium 200 percent zoom", { timeout: 60_000, skip: !zoomExtension }, async () => {
  const folder = await mkdtemp(path.join(tmpdir(), "kundali-account-zoom-"));
  let context;
  try {
    context = await chromium.launchPersistentContext(folder, {
      channel: "chromium", viewport: { width: 660, height: 900 }, reducedMotion: "reduce",
      args: [`--disable-extensions-except=${zoomExtension}`, `--load-extension=${zoomExtension}`],
    });
    await context.route("**/api/auth/refresh", route => route.fulfill({ json: { authenticated: false } }));
    const worker = context.serviceWorkers()[0] ?? await context.waitForEvent("serviceworker");
    const page = context.pages()[0] ?? await context.newPage();
    for (const locale of languages) {
      await openForm(page, "register", locale);
      const zoom = await worker.evaluate(async site => {
        const tab = (await chrome.tabs.query({})).find(candidate => candidate.url?.startsWith(site));
        await chrome.tabs.setZoom(tab.id, 2);
        return chrome.tabs.getZoom(tab.id);
      }, origin);
      assert.equal(zoom, 2);
      await page.waitForFunction(() => devicePixelRatio === 2 && innerWidth <= 330);
      await noHorizontalOverflow(page);
      const email = page.locator("main form input[name=email]");
      await email.focus();
      await email.press("Tab");
      assert.equal(await page.locator(":focus").getAttribute("id"), "register-password");
      if (screenshots) await page.screenshot({ path: path.join(screenshots, `register-${locale}-200.png`) });
    }
  } finally {
    await context?.close();
    await rm(folder, { recursive: true, force: true });
  }
});
