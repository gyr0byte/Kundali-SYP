import assert from "node:assert/strict";
import { mkdir, readFile } from "node:fs/promises";
import { createServer } from "node:http";
import { createServer as createSecureServer } from "node:https";
import { createRequire } from "node:module";
import { join } from "node:path";
import { after, before, test } from "node:test";
import { chromium } from "playwright";

const origin = process.env.KUNDALI_PRIVACY_TEST_ORIGIN ?? "http://127.0.0.1:3167";
const mockPort = 8997;
const tlsCert = process.env.KUNDALI_PRIVACY_TEST_TLS_CERT;
const tlsKey = process.env.KUNDALI_PRIVACY_TEST_TLS_KEY;
assert.equal(Boolean(tlsCert), Boolean(tlsKey), "Provide both loopback fixture TLS paths");
const secureFixture = Boolean(tlsCert);
const mockOrigin = `${secureFixture ? "https" : "http"}://127.0.0.1:${mockPort}`;
const axePath = createRequire(import.meta.url).resolve("axe-core/axe.min.js");
const screenshots = process.env.KUNDALI_PRIVACY_SCREENSHOTS;
const exportText = '{\n  "schema_version": 1, "account": {"email":"fixture@example.test"}, "birth_profiles": []\n}\n';
const password = "synthetic-password";
const endpoints = [];
let browser;
let backend;
let mode;
let deletionGate;
let deleted;

function identity(role) {
  return { id: `privacy-fixture-${role}`, email: `${role}-${"x".repeat(46)}@example.test`, role, language: "en", is_active: true, created_at: "2026-01-01T00:00:00Z" };
}

function session(role) {
  const user = identity(role);
  const exp = Math.floor(Date.now() / 1000) + 3600;
  const encode = value => Buffer.from(JSON.stringify(value)).toString("base64url");
  return { authenticated: true, user, access_token: `${encode({ alg: "HS256" })}.${encode({ sub: user.id, exp })}.fixture`, expires_at: exp * 1000 };
}

before(async () => {
  if (screenshots) await mkdir(screenshots, { recursive: true });
  const respond = async (request, response) => {
    response.setHeader("Access-Control-Allow-Origin", origin);
    response.setHeader("Access-Control-Allow-Headers", "Authorization, Content-Type");
    response.setHeader("Access-Control-Allow-Methods", "GET, DELETE, OPTIONS");
    response.setHeader("Access-Control-Expose-Headers", "Retry-After");
    response.setHeader("Cache-Control", "no-store");
    const json = (status, body) => {
      response.writeHead(status, { "Content-Type": "application/json" });
      response.end(JSON.stringify(body));
    };
    if (request.method === "OPTIONS") return response.writeHead(204).end();
    const route = new URL(request.url, "http://fixture.test").pathname;
    if (route === "/api/v1/me/export") {
      endpoints.push("export");
      if (!request.headers.authorization || deleted) return json(401, { detail: "fixture auth" });
      if (mode.export === 429 || mode.export === 503) response.setHeader("Retry-After", "2");
      if (mode.export) return json(mode.export, { detail: "Private fixture detail" });
      response.writeHead(200, { "Content-Type": "application/json", "Content-Disposition": 'attachment; filename="unsafe-fixture.json"' });
      return response.end(exportText);
    }
    if (route === "/api/v1/me" && request.method === "DELETE") {
      endpoints.push("delete");
      const chunks = [];
      for await (const chunk of request) chunks.push(chunk);
      const body = JSON.parse(Buffer.concat(chunks));
      if (!request.headers.authorization || body.confirm !== true || Object.keys(body).length !== 2) return json(422, {});
      if (deletionGate) await deletionGate.promise;
      if (body.password !== password) return json(401, { detail: "Account or password could not be verified" });
      if (mode.delete === "last") return json(409, { detail: "Cannot delete the last active administrator" });
      if (mode.delete === "rate" || mode.delete === "busy") {
        response.setHeader("Retry-After", "2");
        return mode.delete === "rate" ? json(429, {}) : json(503, { detail: "Account deletion is busy" });
      }
      if (mode.delete === "ambiguous") {
        deleted = true;
        return response.destroy();
      }
      deleted = true;
      return response.writeHead(204).end();
    }
    if (!request.headers.authorization) return json(401, {});
    return json(200, { items: [], total: 0, limit: 20, offset: 0 });
  };
  backend = secureFixture
    ? createSecureServer({ cert: await readFile(tlsCert), key: await readFile(tlsKey) }, respond)
    : createServer(respond);
  await new Promise((resolve, reject) => backend.listen(mockPort, "127.0.0.1", resolve).once("error", reject));
  browser = await chromium.launch({ args: ["--disable-breakpad", "--disable-crash-reporter"] });
});

after(async () => {
  await browser?.close();
  backend?.closeAllConnections();
  await new Promise(resolve => backend?.close(resolve) ?? resolve());
});

async function withPage(fn, options = {}) {
  endpoints.length = 0;
  mode = {};
  deleted = false;
  deletionGate = null;
  const context = await browser.newContext({
    viewport: { width: 1440, height: 950 },
    reducedMotion: "reduce",
    timezoneId: "Asia/Kathmandu",
    ignoreHTTPSErrors: secureFixture,
  });
  const role = options.role ?? "user";
  const roleSession = session(role);
  const errors = [];
  let refreshGate;
  let refreshCount = 0;
  try {
    if (options.noLocks) await context.addInitScript(() => Object.defineProperty(navigator, "locks", { value: undefined }));
    if (!options.signedOut) await context.addCookies([{ name: "kundali_refresh_token", value: "disposable-fixture", domain: "127.0.0.1", path: "/api/auth", httpOnly: true, secure: origin.startsWith("https:"), sameSite: "Lax" }]);
    await context.route(/^https?:/, route => {
      const url = new URL(route.request().url());
      return [origin, mockOrigin].includes(url.origin) ? route.continue() : route.abort("blockedbyclient");
    });
    await context.route("**/api/v1/me/export", async route => {
      const url = new URL(route.request().url());
      if (url.origin === mockOrigin) return route.continue();
      const response = await route.fetch({ url: `${mockOrigin}${url.pathname}${url.search}`, maxRedirects: 0 });
      return route.fulfill({ response });
    });
    await context.route("**/api/auth/refresh", async route => {
      refreshCount += 1;
      if (refreshGate) {
        const gate = refreshGate;
        refreshGate = null;
        const staleSession = roleSession;
        gate.entered.resolve();
        await gate.release.promise;
        return route.fulfill({ json: staleSession });
      }
      return route.fulfill({ json: deleted || options.signedOut ? { authenticated: false } : roleSession });
    });
    const page = await context.newPage();
    page.on("pageerror", error => errors.push(error.message));
    const controls = {
      context,
      roleSession,
      refreshCount: () => refreshCount,
      holdRefresh() {
        refreshGate = { entered: Promise.withResolvers(), release: Promise.withResolvers() };
        return refreshGate;
      },
    };
    await fn(page, controls);
    assert.deepEqual(errors, []);
  } finally {
    refreshGate?.release.resolve();
    deletionGate?.resolve();
    await context.close();
  }
}

const privacy = (page, lang = "en") => page.goto(`${origin}/privacy?lang=${lang}`);
const exportButton = page => page.getByRole("button", { name: "Download JSON" });
const deleteButton = page => page.getByRole("button", { name: "Delete account…" });
const dialog = page => page.getByRole("dialog", { name: "Permanently delete your account?" });

async function fillDelete(page, value = password) {
  await dialog(page).getByRole("checkbox").check();
  await dialog(page).getByLabel("Current password").fill(value);
  return dialog(page).getByRole("button", { name: "Permanently delete account" });
}

test("authenticated account privacy navigation for each role and signed-out gate", { timeout: 100_000 }, async () => {
  for (const [role, path] of Object.entries({ user: "/user", astrologer: "/astrologer", admin: "/admin" })) {
    await withPage(async page => {
      await page.goto(`${origin}${path}`, { waitUntil: "domcontentloaded", timeout: 60_000 });
      await page.locator("header summary").filter({ hasText: /^Account/ }).click();
      await page.getByRole("link", { name: "Account privacy" }).click();
      await page.getByRole("heading", { name: "Account privacy" }).waitFor();
      await exportButton(page).waitFor();
      assert.equal(await page.getByRole("link", { name: "Back to workspace" }).getAttribute("href"), path);
      await page.getByRole("region", { name: "Account data" }).getByText(identity(role).email, { exact: true }).waitFor();
    }, { role });
  }
  await withPage(async page => {
    await privacy(page, "ne");
    assert.equal(await page.getByRole("link", { name: "साइन इन गर्नुहोस्" }).getAttribute("href"), "/login?redirect=%2Fprivacy%3Flang%3Dne&lang=ne");
    assert.equal(await page.locator("#data-export").count(), 0);
    await page.goto(`${origin}/account-deleted`);
    await page.getByRole("heading", { name: "Account deletion confirmation" }).waitFor();
    assert.equal(await page.getByText("Your account was deleted").count(), 0);
  }, { signedOut: true });
});

test("download preserves exact JSON bytes and handles export errors and Retry-After", { timeout: 55_000 }, async () => {
  await withPage(async page => {
    await page.addInitScript(() => {
      const revoke = URL.revokeObjectURL;
      window.revokedExports = 0;
      URL.revokeObjectURL = url => { window.revokedExports += 1; revoke.call(URL, url); };
    });
    await privacy(page);
    const pending = page.waitForEvent("download");
    await exportButton(page).click();
    const attachment = await pending;
    assert.equal(attachment.suggestedFilename(), "kundali-account-export.json");
    assert.equal(await readFile(await attachment.path(), "utf8"), exportText);
    await page.getByRole("status").filter({ hasText: "The JSON download has started" }).waitFor();
    await page.waitForFunction(() => window.revokedExports === 1);
    assert.deepEqual(await page.evaluate(() => [localStorage.length, sessionStorage.length]), [0, 0]);
    for (const [status, message] of [[401, "session could not be verified"], [409, "data changed"], [413, "exceeds the download limit"], [429, "Too many attempts"], [503, "temporarily unavailable"], [500, "could not be downloaded"]]) {
      mode.export = status;
      await exportButton(page).click();
      await page.getByRole("alert").filter({ hasText: message }).waitFor();
      assert.equal(await page.getByText("Private fixture detail").count(), 0);
      if (status === 429 || status === 503) {
        assert.equal(await exportButton(page).isDisabled(), true);
        await page.waitForFunction(() => [...document.querySelectorAll("button")].some(button => button.textContent === "Download JSON" && !button.disabled));
      }
    }
    assert.equal(endpoints.filter(item => item === "export").length, 7);
  });
});

test("keyboard confirmation, password reset on close, rejection, cooldown and no replay", { timeout: 55_000 }, async () => {
  await withPage(async (page, controls) => {
    await privacy(page);
    await deleteButton(page).focus();
    await page.keyboard.press("Enter");
    assert.equal(await dialog(page).getByRole("button", { name: "Cancel" }).evaluate(element => element === document.activeElement), true);
    assert.equal(await dialog(page).getByRole("button", { name: "Permanently delete account" }).isDisabled(), true);
    await fillDelete(page);
    await page.keyboard.press("Escape");
    await dialog(page).waitFor({ state: "hidden" });
    assert.equal(await deleteButton(page).evaluate(element => element === document.activeElement), true);
    assert.deepEqual(endpoints, []);
    await deleteButton(page).click();
    assert.equal(await dialog(page).getByLabel("Current password").inputValue(), "");
    assert.equal(await dialog(page).getByRole("checkbox").isChecked(), false);
    const baseline = controls.refreshCount();
    await (await fillDelete(page, "wrong-fixture-password")).click();
    await dialog(page).getByRole("alert").filter({ hasText: "If repeated attempts have locked your account" }).waitFor();
    assert.equal(await dialog(page).getByLabel("Current password").inputValue(), "");
    assert.equal(controls.refreshCount(), baseline);
    for (const [failure, message] of [["last", "last active administrator"], ["rate", "Too many attempts"], ["busy", "temporarily unavailable"]]) {
      mode.delete = failure;
      const button = await fillDelete(page);
      await button.click();
      await dialog(page).getByRole("alert").filter({ hasText: message }).waitFor();
      if (failure !== "last") {
        await dialog(page).getByLabel("Current password").fill(password);
        assert.equal(await button.isDisabled(), true);
        await page.waitForFunction(() => [...document.querySelectorAll("dialog button")].some(item => item.type === "submit" && !item.disabled));
      }
    }
    assert.equal(endpoints.filter(item => item === "delete").length, 4);
    assert.equal((await controls.context.cookies()).some(cookie => cookie.name === "kundali_refresh_token"), true);
  }, { role: "admin" });
});

test("204 is required for cleanup and a late refresh and stale broadcast cannot restore the account", { timeout: 55_000 }, async () => {
  await withPage(async (page, { context, roleSession, holdRefresh }) => {
    await privacy(page);
    await exportButton(page).waitFor();
    const gate = holdRefresh();
    const sibling = await context.newPage();
    await sibling.goto(`${origin}/privacy`);
    await gate.entered.promise;
    deletionGate = Promise.withResolvers();
    try {
      await deleteButton(page).click();
      await (await fillDelete(page)).click();
      await dialog(page).getByRole("status").filter({ hasText: "Waiting for deletion confirmation" }).waitFor();
      await page.keyboard.press("Escape");
      assert.equal(await dialog(page).isVisible(), true);
      assert.equal((await context.cookies()).some(cookie => cookie.name === "kundali_refresh_token"), true);
      assert.equal(await page.getByText(identity("user").email, { exact: true }).count(), 1);
      deletionGate.resolve();
      await page.getByRole("heading", { name: "Your account was deleted" }).waitFor();
      assert.equal((await context.cookies()).some(cookie => cookie.name === "kundali_refresh_token"), false);
      await sibling.getByRole("link", { name: "Sign in" }).waitFor();
      const finishedRefresh = sibling.waitForResponse(response => response.url().endsWith("/api/auth/refresh"));
      gate.release.resolve();
      await finishedRefresh;
      await sibling.evaluate(data => {
        const channel = new BroadcastChannel("kundali-auth");
        channel.postMessage({ type: "SESSION_UPDATED", senderId: "late-fixture", user: data.user, accessToken: data.access_token, expiresAtMs: data.expires_at });
        channel.close();
      }, roleSession);
      await sibling.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
      assert.equal(await exportButton(sibling).count(), 0);
      assert.equal(await page.getByText(identity("user").email).count(), 0);
      assert.equal(endpoints.filter(item => item === "delete").length, 1);
      await privacy(page);
      await page.getByRole("link", { name: "Sign in" }).waitFor();
    } finally {
      gate.release.resolve();
    }
  }, { noLocks: true });
});

test("a disconnect after dispatch keeps the session and never replays the deletion", { timeout: 40_000 }, async () => {
  await withPage(async (page, { context, refreshCount }) => {
    mode.delete = "ambiguous";
    await privacy(page);
    await deleteButton(page).click();
    const baseline = refreshCount();
    await (await fillDelete(page)).click();
    await dialog(page).getByRole("alert").filter({ hasText: "account may have been deleted" }).waitFor();
    await page.keyboard.press("Escape");
    await dialog(page).waitFor({ state: "hidden" });
    assert.equal(await deleteButton(page).getAttribute("aria-disabled"), "true");
    assert.equal(await page.getByText(identity("user").email, { exact: true }).count(), 1);
    assert.equal((await context.cookies()).some(cookie => cookie.name === "kundali_refresh_token"), true);
    assert.equal(endpoints.filter(item => item === "delete").length, 1);
    assert.equal(refreshCount(), baseline);
  });
});

test("bilingual privacy sections and dialog fit all required widths with reduced motion", { timeout: 65_000 }, async () => {
  await withPage(async page => {
    await privacy(page);
    await exportButton(page).waitFor();
    await page.addScriptTag({ path: axePath });
    const scan = () => page.evaluate(async () => (await window.axe.run({ runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] })).violations.map(({ id, nodes }) => ({ id, nodes: nodes.map(({ target }) => target) })));
    for (const [width, height] of [[1440, 950], [1280, 900], [820, 950], [768, 950], [390, 812], [320, 720]]) {
      await page.setViewportSize({ width, height });
      for (const lang of ["en", "ne"]) {
        const nepali = lang === "ne";
        await page.getByRole("button", { name: nepali ? "नेपाली" : "EN", exact: true }).click();
        assert.equal(await page.locator("html").getAttribute("lang"), lang);
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth && matchMedia("(prefers-reduced-motion: reduce)").matches), true);
        assert.equal(await page.locator("main section h2").count(), 5);
        if (width === 320) assert.deepEqual(await scan(), []);
        const screenshotStyle = "nextjs-portal { display: none !important; }";
        if (screenshots) await page.screenshot({ path: join(screenshots, `privacy-${lang}-${width}.png`), fullPage: true, style: screenshotStyle });
        await page.getByRole("button", { name: nepali ? "खाता मेटाउनुहोस्…" : "Delete account…", exact: true }).click();
        const modal = page.getByRole("dialog");
        await modal.waitFor();
        if (width === 320) assert.deepEqual(await scan(), []);
        assert.equal(await modal.evaluate(element => {
          const bounds = element.getBoundingClientRect();
          return bounds.left >= 0 && bounds.right <= innerWidth && bounds.top >= 0 && bounds.bottom <= innerHeight && element.scrollWidth <= element.clientWidth;
        }), true);
        if (screenshots && (width === 1440 || width === 390 || width === 320)) await page.screenshot({ path: join(screenshots, `delete-dialog-${lang}-${width}.png`), style: screenshotStyle });
        await page.keyboard.press("Escape");
        await modal.waitFor({ state: "hidden" });
      }
    }
    await page.getByRole("button", { name: "खाता मेटाउनुहोस्…", exact: true }).click();
    const modal = page.getByRole("dialog");
    await modal.getByRole("checkbox").check();
    await modal.getByLabel("हालको पासवर्ड").fill(password);
    await modal.getByRole("button", { name: "खाता स्थायी रूपमा मेटाउनुहोस्", exact: true }).click();
    await page.getByRole("heading", { name: "तपाईंको खाता मेटियो" }).waitFor();
    await page.locator("html[lang=ne]").waitFor();
    assert.equal(await page.locator("html").getAttribute("lang"), "ne");
    if (screenshots) await page.screenshot({ path: join(screenshots, "account-deleted-ne-320.png") });
  });
});
