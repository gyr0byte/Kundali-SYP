import assert from "node:assert/strict";
import { randomBytes } from "node:crypto";
import { mkdir, mkdtemp, realpath, rm } from "node:fs/promises";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import path from "node:path";
import { test } from "node:test";
import { chromium } from "playwright";

const origin = process.env.KUNDALI_PASSWORD_TEST_ORIGIN ?? "http://127.0.0.1:3220";
const screenshots = process.env.KUNDALI_PASSWORD_SCREENSHOTS;
const zoomExtension = process.env.KUNDALI_ACCOUNT_ZOOM_EXTENSION;
const axePath = createRequire(import.meta.url).resolve("axe-core/axe.min.js");
const email = "password-flow@example.com";
const password = () => randomBytes(24).toString("base64url");
const resetCredential = () => randomBytes(32).toString("base64url");
const account = { id: "password-browser-fixture", email, role: "user", language: "en", is_active: true, created_at: "2026-01-01T00:00:00Z" };

if (screenshots) await mkdir(screenshots, { recursive: true });

async function routeRefresh(context, currentAccount = () => null) {
  await context.route("**/api/auth/refresh", (route) => {
    const user = currentAccount();
    if (!user) return route.fulfill({ json: { authenticated: false } });
    const expiry = Math.floor(Date.now() / 1000) + 900;
    const jwt = `fixture.${Buffer.from(JSON.stringify({ sub: user.id, exp: expiry })).toString("base64url")}.fixture`;
    return route.fulfill({ json: { authenticated: true, user, access_token: jwt, expires_at: expiry * 1000 } });
  });
}

async function checkSurface(page, label, locale, zoomed = false) {
  await page.waitForFunction((lang) => document.documentElement.lang === lang, locale);
  await page.evaluate(() => document.fonts.ready);
  await page.addScriptTag({ path: axePath });
  const violations = await page.evaluate(async () => (await window.axe.run({
    runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"],
  })).violations.map(({ id, nodes }) => ({ id, nodes: nodes.map(({ target }) => target) })));
  assert.deepEqual(violations, [], label);
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), label);
  if (screenshots) {
    const url = new URL(page.url());
    assert.equal(url.hash, "");
    assert.equal(url.searchParams.has("token"), false);
    assert.ok(await page.locator("input[type=password]").evaluateAll((inputs) => inputs.every((input) => !input.value)));
    if (zoomed) await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
    await page.screenshot({ path: path.join(screenshots, `${label}.png`), fullPage: !zoomed });
  }
}

async function openReset(page, locale, legacy = false) {
  const supplied = resetCredential();
  const resetPage = `${origin}/auth/reset-password?lang=${locale}`;
  let response;
  try {
    response = await page.goto(resetPage + (legacy ? "&token=" : "#token=") + supplied);
  } catch {
    throw new Error("Reset page navigation failed");
  }
  // A new fragment on the same route does not generate a navigation response.
  response ??= await page.request.get(resetPage);
  assert.match(response.headers()["cache-control"], /no-store/);
  assert.equal(response.headers()["referrer-policy"], "no-referrer");
  await page.locator("input[name=new-password]").waitFor();
  const location = new URL(page.url());
  assert.equal(location.hash, "");
  assert.equal(location.searchParams.has("token"), false);
  return supplied;
}

async function setNewPassword(page, value, confirmation = value) {
  await page.locator("input[name=new-password]").fill(value);
  await page.locator("input[name=confirm-password]").fill(confirmation);
}

for (const locale of ["en", "ne"]) {
  test(`password recovery and reset in ${locale}`, { timeout: 60_000 }, async () => {
    const browser = await chromium.launch();
    try {
      const context = await browser.newContext({
        viewport: { width: locale === "en" ? 1440 : 320, height: 850 }, reducedMotion: "reduce",
      });
      await routeRefresh(context);
      let accepted = 0;
      await context.route("**/api/auth/forgot-password", async (route) => {
        const data = route.request().postDataJSON();
        assert.equal(data.email, email);
        assert.equal(route.request().headers()["x-kundali-csrf"], "1");
        assert.equal((await route.request().allHeaders()).origin, origin);
        accepted++;
        return route.fulfill({ status: 202 });
      });
      let resetCalls = 0;
      let issued;
      let resetCode = "NEW_PASSWORD_REJECTED";
      await context.route("**/api/auth/reset-password", async (route) => {
        resetCalls++;
        const request = route.request();
        if (request.postDataJSON().token !== issued) throw new Error("Reset credential mismatch");
        const headers = await request.allHeaders();
        assert.equal(headers.origin, origin);
        assert.equal(headers.referer, undefined);
        return resetCode ? route.fulfill({ status: 400, json: { error: { code: resetCode } } })
          : route.fulfill({ status: 204 });
      });
      const page = await context.newPage();
      await page.goto(`${origin}/login?lang=${locale}`);
      await page.locator('main a[href^="/auth/forgot-password"]').click();
      const recoveryEmail = page.locator("#recovery-email");
      await recoveryEmail.waitFor();
      assert.equal(await recoveryEmail.getAttribute("autocomplete"), "username");
      await checkSurface(page, `recovery-${locale}`, locale);
      await recoveryEmail.fill(email);
      await recoveryEmail.press("Enter");
      await page.locator("#password-feedback[role=status]").waitFor();
      assert.equal(accepted, 1);

      issued = await openReset(page, locale, locale === "ne");
      assert.equal(resetCalls, 0, "Opening the link must never consume it");
      assert.equal(await page.locator("input[name=new-password]").getAttribute("autocomplete"), "new-password");
      await checkSurface(page, `reset-${locale}`, locale);
      await setNewPassword(page, password(), password());
      await page.locator("main button[type=submit]").click();
      await page.locator("input[name=confirm-password]:focus").waitFor();
      assert.equal(resetCalls, 0);
      await setNewPassword(page, password());
      await page.locator("main button[type=submit]").click();
      await page.locator("input[name=new-password][aria-invalid=true]").waitFor();
      resetCode = null;
      await setNewPassword(page, password());
      await page.locator("input[name=confirm-password]").press("Enter");
      await page.locator("#password-feedback[role=status]:focus").waitFor();
      assert.equal(resetCalls, 2);
      const storage = await page.evaluate(() => JSON.stringify([localStorage, sessionStorage, document.cookie]));
      if (storage.includes(issued)) throw new Error("Reset credential persisted in browser storage");

      issued = await openReset(page, locale);
      resetCode = "RESET_LINK_INVALID";
      await setNewPassword(page, password());
      await page.locator("main button[type=submit]").click();
      await page.locator('main a[href^="/auth/forgot-password"]').waitFor();
      assert.equal(resetCalls, 3);
    } finally {
      await browser.close();
    }
  });

  test(`authenticated password change in ${locale}`, { timeout: 60_000 }, async () => {
    const browser = await chromium.launch();
    try {
      const context = await browser.newContext({
        viewport: { width: locale === "en" ? 1440 : 320, height: 850 }, reducedMotion: "reduce",
      });
      let user = { ...account, role: locale === "en" ? "admin" : "astrologer" };
      await routeRefresh(context, () => user);
      let posts = 0;
      await context.route("**/api/auth/change-password", async (route) => {
        posts++;
        const headers = await route.request().allHeaders();
        assert.ok(headers.authorization?.startsWith("Bearer "));
        assert.equal(headers.origin, origin);
        if (posts === 1) return route.fulfill({ status: 400, json: { error: { code: "CURRENT_PASSWORD_REJECTED" } } });
        user = null;
        return route.fulfill({ status: 204 });
      });
      const page = await context.newPage();
      await page.goto(`${origin}/privacy?lang=${locale}`);
      await page.locator('main a[href^="/privacy/password"]').click();
      const current = page.locator("input[name=current-password]");
      assert.equal(await current.getAttribute("autocomplete"), "current-password");
      await checkSurface(page, `change-${locale}`, locale);
      for (let i = 0; i < 2; i++) {
        await current.fill(password());
        await setNewPassword(page, password());
        await page.locator("input[name=confirm-password]").press("Enter");
        await page.locator(i === 0 ? "input[name=current-password][aria-invalid=true]" : "#password-feedback[role=status]:focus").waitFor();
      }
      assert.equal(posts, 2);
      assert.equal(await page.locator("main form").count(), 0);
      await page.locator('#auth-form-panel:visible a[href^="/login"]').click();
      await page.locator("#login-email").waitFor();
    } finally {
      await browser.close();
    }
  });
}

test("password forms reflow at actual 200% Chromium zoom", { timeout: 60_000, skip: !zoomExtension }, async () => {
  const tempRoot = await realpath(tmpdir());
  const profile = await mkdtemp(path.join(tempRoot, "kundali-password-zoom-"));
  let context;
  try {
    context = await chromium.launchPersistentContext(profile, {
      channel: "chromium", viewport: { width: 660, height: 900 }, reducedMotion: "reduce",
      args: [`--disable-extensions-except=${zoomExtension}`, `--load-extension=${zoomExtension}`],
    });
    await routeRefresh(context, () => account);
    const worker = context.serviceWorkers()[0] ?? await context.waitForEvent("serviceworker");
    const page = context.pages()[0] ?? await context.newPage();
    for (const locale of ["en", "ne"]) {
      await openReset(page, locale);
      const zoom = await worker.evaluate(async site => {
        const tab = (await chrome.tabs.query({})).find(candidate => candidate.url?.startsWith(site));
        await chrome.tabs.setZoom(tab.id, 2);
        return chrome.tabs.getZoom(tab.id);
      }, origin);
      assert.equal(zoom, 2);
      await page.waitForFunction(() => devicePixelRatio === 2 && innerWidth <= 330);
      const field = page.locator("input[name=new-password]");
      await field.focus();
      await field.press("Tab");
      await page.locator("input[name=confirm-password]:focus").waitFor();
      await checkSurface(page, `reset-${locale}-200`, locale, true);
    }
  } finally {
    await context?.close();
    const target = await realpath(profile);
    if (path.dirname(target) === tempRoot && path.basename(target).startsWith("kundali-password-zoom-")) {
      await rm(target, { recursive: true });
    }
  }
});
