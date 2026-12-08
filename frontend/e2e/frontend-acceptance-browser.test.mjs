import assert from "node:assert/strict";
import { mkdir, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";
import { test } from "node:test";
import { chromium, firefox, webkit } from "playwright";
import { SAMPLE_NORTH_LONDON_CHART_FACTS, SAMPLE_NORTH_LONDON_PROFILE } from "../src/lib/kundali/sample-north-london.ts";
import { acceptanceDasha, acceptancePositions, mockAcceptanceSignIn, signInWithAcceptanceFixture } from "./acceptance-fixtures.mjs";

const origin = process.env.KUNDALI_ACCEPTANCE_ORIGIN ?? "http://127.0.0.1:3196";
const evidence = process.env.KUNDALI_ACCEPTANCE_EVIDENCE;
const screenshots = process.env.KUNDALI_ACCEPTANCE_SCREENSHOTS;
const engines = { chromium, firefox, webkit };
const stamp = "2026-12-07T00:00:00Z";
const profileId = "11111111-1111-4111-8111-111111111141";
const snapshot = "11111111-1111-4111-8111-111111111142";
const member = { id: "11111111-1111-4111-8111-111111111143", email: "synthetic-member@example.test", role: "user", is_active: true, created_at: stamp };
const axePath = createRequire(import.meta.url).resolve("axe-core/axe.min.js");

async function noOverflow(page) {
  await page.evaluate(async () => {
    await document.fonts.ready;
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  });
  const overflow = await page.evaluate(() => {
    // Window and document dimensions round separately at fractional device scaling.
    if (document.documentElement.scrollWidth <= innerWidth + 1) return null;
    return {
      viewport: innerWidth,
      document: document.documentElement.scrollWidth,
      elements: [...document.querySelectorAll("body *")].flatMap(element => {
        const { right, width } = element.getBoundingClientRect();
        return width && right > innerWidth + 1
          ? [{ tag: element.tagName, className: element.getAttribute("class"), right: Math.round(right) }]
          : [];
      }).slice(0, 12),
    };
  });
  assert.equal(overflow, null, `Horizontal overflow at ${new URL(page.url()).pathname}: ${JSON.stringify(overflow)}`);
}

async function timing(page) {
  return page.evaluate(() => {
    const nav = performance.getEntriesByType("navigation")[0];
    const round = (value) => Math.round(value * 10) / 10;
    return { observedMs: round(performance.now()), ttfbMs: round(nav.responseStart),
      domContentLoadedMs: round(nav.domContentLoadedEventEnd), loadMs: round(nav.loadEventEnd),
      layoutShift: window.fixtureLayoutShifts ?? null, shiftedElements: window.fixtureShiftedElements ?? null,
      viewportWidth: innerWidth, devicePixelRatio,
    };
  });
}

async function scanMain(page) {
  if (!await page.evaluate(() => Boolean(window.axe))) await page.addScriptTag({ path: axePath });
  return page.evaluate(async () => (await window.axe.run("main", { runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] })).violations.map(({ id, nodes }) => ({ id, nodes: nodes.map(({ target }) => target) })));
}

async function periodButtonNames(page) {
  const buttons = page.locator("button.workspace-period-segment");
  await buttons.first().waitFor();
  return Promise.all((await buttons.all()).map(async button => ({
    visible: await button.innerText(),
    name: await button.getAttribute("aria-label"),
    accessible: await button.ariaSnapshot(),
  })));
}

async function fixture(browser, role, width, report) {
  const account = { id: "11111111-1111-4111-8111-111111111111", email: `${role}-fixture@example.test`, role,
    language: "en", is_active: true, created_at: stamp };
  const profile = { ...SAMPLE_NORTH_LONDON_PROFILE, id: profileId, owner_id: account.id, label: "Synthetic chart acceptance",
    bs_conversion_status: "resolved", created_at: stamp, updated_at: stamp };
  const context = await browser.newContext({ viewport: { width, height: 860 }, reducedMotion: "reduce", locale: "en-US", serviceWorkers: "block" });
  const pending = [];
  const errors = [];
  const requests = [];
  await context.addInitScript(() => {
    if (!PerformanceObserver.supportedEntryTypes?.includes("layout-shift")) return;
    window.fixtureLayoutShifts = 0;
    window.fixtureShiftedElements = [];
    new PerformanceObserver(list => {
      for (const entry of list.getEntries()) {
        if (entry.hadRecentInput) continue;
        window.fixtureLayoutShifts += entry.value;
        window.fixtureShiftedElements.push({
          value: entry.value,
          elements: entry.sources.map(({ node }) => node?.nodeName ?? null),
        });
      }
    }).observe({ type: "layout-shift", buffered: true });
  });
  await context.route(url => /https?:/.test(url.protocol) && (url.origin !== origin || url.pathname.startsWith("/api/")), route => {
    const url = new URL(route.request().url());
    pending.push(url.pathname);
    return route.abort();
  });
  await mockAcceptanceSignIn(context, account);
  await context.route("http://localhost:8000/api/v1/**", (route) => {
    const { pathname, searchParams } = new URL(route.request().url());
    const method = route.request().method();
    const headers = { "Access-Control-Allow-Origin": origin, "Access-Control-Allow-Headers": "Authorization, Content-Type",
      "Access-Control-Allow-Methods": "GET, POST, OPTIONS", "Access-Control-Expose-Headers": "Location" };
    if (method === "OPTIONS") return route.fulfill({ status: 204, headers });
    requests.push({ method, pathname, search: searchParams.toString() });
    assert.match(route.request().headers().authorization ?? "", /^Bearer /);
    const list = items => ({ items, total: items.length, limit: Number(searchParams.get("limit") ?? 20), offset: 0 });
    const json = (value, extra) => route.fulfill({ json: value, headers: { ...headers, ...extra } });
    if (pathname === "/api/v1/profiles" && method === "GET") return json(list([profile]));
    if (pathname === `/api/v1/profiles/${profileId}/chart` && method === "POST") return json({
      profile_id: profileId, profile_updated_at: stamp, input_calendar: "AD", time_certainty: "exact",
      chart: { ...SAMPLE_NORTH_LONDON_CHART_FACTS, chart_id: "c_acceptance" },
    }, { Location: `/api/v1/charts/${snapshot}` });
    if (pathname === `/api/v1/charts/${snapshot}/dasha`) return json(acceptanceDasha(snapshot, "c_acceptance", searchParams.get("as_of")));
    if (pathname === "/api/v1/chat" && method === "POST") return json({ language: "en", outcome: "insufficient_knowledge",
      answer: "No approved source is available for this question.", claims: [], citations: [], disclaimer: "Traditional framing.",
      snapshot: null, evaluated_at: null, reviewable_claim: null });
    if (pathname === "/api/v1/transits/positions") return json(acceptancePositions(searchParams.get("date") ?? stamp));
    if (pathname === "/api/v1/admin/users" && method === "GET") return json(list([account, member]));
    if (["/api/v1/review/queue", "/api/v1/admin/astrologers", "/api/v1/admin/audit"].includes(pathname) && method === "GET") return json(list([]));
    pending.push(`${method} ${pathname}`);
    return route.abort();
  });
  const page = await context.newPage();
  page.setDefaultTimeout(18_000);
  page.on("pageerror", error => errors.push(error.message));
  page.on("console", message => { if (message.type() === "error") errors.push(message.text()); });
  page.on("requestfailed", request => {
    if (!/aborted|cancelled|canceled|NS_BINDING_ABORTED|interrupted/i.test(request.failure()?.errorText ?? "")) pending.push(new URL(request.url()).pathname);
  });
  report.requests[role] = requests;
  report.unexpected[role] = { errors, network: pending };
  return { context, page, account, requests };
}

for (const engine of (process.env.KUNDALI_ACCEPTANCE_ENGINES ?? "chromium,firefox,webkit").split(",")) {
  test(`${engine} production-build acceptance smoke`, { timeout: 150_000 }, async () => {
    const report = { engine, requests: {}, unexpected: {} };
    const browser = await engines[engine].launch();
    try {
      report.version = browser.version();
      const { page, context, account } = await fixture(browser, "user", 375, report);
      await page.goto(`${origin}/?lang=ne`, { waitUntil: "commit" });
      await page.waitForFunction(() => document.documentElement.lang === "ne");
      await noOverflow(page);
      await page.getByRole("heading", { level: 1, name: "तपाईं जन्मेको त्यो क्षण।" }).waitFor();
      await page.waitForFunction(() => [...document.fonts].some(face => face.family.includes("Kundali Noto Sans Devanagari") && face.status === "loaded"));
      assert.equal(await page.evaluate(() => matchMedia("(prefers-reduced-motion: reduce)").matches), true);
      report.landing = await timing(page);
      assert.equal(await page.locator('footer a[href="/privacy?lang=ne"]').count(), 1);
      if (screenshots && engine === "webkit") await page.screenshot({ path: path.join(screenshots, "webkit-landing-ne.png") });

      await page.goto(`${origin}/register?lang=ne`, { waitUntil: "commit" });
      await page.locator('input[type="email"]').waitFor();
      await page.waitForFunction(() => document.documentElement.lang === "ne");
      await noOverflow(page);
      await signInWithAcceptanceFixture(page, origin, "/user", account, true);
      await page.locator("#active-profile-select").selectOption(profileId);
      report.initialProfileRequests = report.requests.user.filter(item => item.pathname === "/api/v1/profiles").length;
      assert.equal(report.initialProfileRequests, 1);
      // A direct navigation measures authenticated document startup separately from the client-side sign-in transition.
      await page.goto(`${origin}/user`, { waitUntil: "commit" });
      await page.locator("#active-profile-select").waitFor();
      await noOverflow(page);
      report.workspace = await timing(page);
      await page.getByRole("button", { name: "Calculate Chart", exact: true }).click();
      const northChart = page.getByRole("group", { name: /North Indian/ });
      await northChart.getByRole("button").first().waitFor();
      const northLagna = northChart.getByRole("button", { name: /House 1:/ });
      await northLagna.press("Enter");
      assert.equal(await northLagna.getAttribute("aria-pressed"), "true");
      await page.getByRole("button", { name: /South Indian/ }).click();
      const southChart = page.getByRole("group", { name: /South Indian/ });
      await southChart.getByRole("button").first().waitFor();
      await noOverflow(page);
      if (screenshots && engine === "chromium") await southChart.screenshot({ path: path.join(screenshots, "chromium-chart-en.png") });

      await page.getByRole("main").getByRole("link", { name: "Grounded Assistant", exact: true }).click();
      await page.getByLabel("Your question").fill("What is the role of a sign?");
      await page.getByRole("button", { name: "Send question", exact: true }).press("Enter");
      await page.getByText("No approved source is available for this question.", { exact: true }).waitFor();
      await page.locator('button[aria-controls="workspace-navigation"]').click();
      await page.locator('nav a[href="/user/transits"]').click();
      await page.getByRole("table", { name: "Planetary positions" }).waitFor();
      const date = page.locator('input[name="evaluated-at"]');
      await date.fill("2026-12-07T15:30");
      await Promise.all([
        page.waitForResponse(response => new URL(response.url()).searchParams.get("date") === "2026-12-07T15:30:00.000Z"),
        page.getByRole("button", { name: "Calculate positions", exact: true }).click(),
      ]);
      await noOverflow(page);
      if (screenshots && engine === "firefox") await date.screenshot({ path: path.join(screenshots, "firefox-native-date-en.png") });
      await page.locator("header summary").click();
      await page.locator('header a[href^="/privacy"]').click();
      await page.getByRole("button", { name: "Download JSON", exact: true }).waitFor();
      await noOverflow(page);
      await context.close();

      for (const result of Object.values(report.unexpected)) assert.deepEqual(result, { errors: [], network: [] });
    } finally {
      await browser.close();
      if (evidence) {
        await mkdir(evidence, { recursive: true });
        await writeFile(path.join(evidence, `${engine}-smoke.json`), JSON.stringify(report, null, 2));
      }
    }
  });

  test(`${engine} chart and Dasha accessibility`, { timeout: 95_000 }, async () => {
    const report = { engine, requests: {}, unexpected: {} };
    const browser = await engines[engine].launch();
    try {
      report.version = browser.version();
      const { page, account } = await fixture(browser, "user", 390, report);
      await signInWithAcceptanceFixture(page, origin, "/user", account);
      await page.locator("#active-profile-select").selectOption(profileId);
      await page.getByRole("button", { name: "Calculate Chart", exact: true }).click();
      report.chart = [];
      for (const [language, formats] of [
        ["EN", ["South Indian", "North Indian"]],
        ["नेपाली", ["दक्षिण भारतीय", "उत्तर भारतीय"]],
      ]) {
        await page.getByRole("button", { name: language, exact: true }).click();
        for (const format of formats) {
          await page.getByRole("button", { name: format, exact: true }).click();
          const cells = page.getByRole("group", { name: new RegExp(format) }).getByRole("button");
          await cells.first().waitFor();
          assert.equal(await cells.count(), 12);
          const names = await periodButtonNames(page);
          report.chart.push({ language, format, names, axe: await scanMain(page) });
        }
      }
      for (const result of report.chart) {
        assert.deepEqual(result.axe, [], `${result.language} ${result.format}`);
        assert.equal(result.names.length, 9);
        for (const { visible, name, accessible } of result.names) {
          assert.ok(visible && name.startsWith(`${visible} · `), `Visible ${visible} is missing from ${name}`);
          assert.ok(accessible.includes(name), `Accessible tree is missing ${name}`);
        }
      }
    } finally {
      await browser.close();
      if (evidence) {
        await mkdir(evidence, { recursive: true });
        await writeFile(path.join(evidence, `${engine}-chart.json`), JSON.stringify(report, null, 2));
      }
    }
  });

  test(`${engine} operational workspace smoke`, { timeout: 90_000 }, async () => {
    const report = { engine, requests: {}, unexpected: {} };
    const browser = await engines[engine].launch();
    try {
      report.version = browser.version();
      const practitioner = await fixture(browser, "astrologer", 768, report);
      await signInWithAcceptanceFixture(practitioner.page, origin, "/astrologer", practitioner.account);
      await practitioner.page.getByText("Review access verified", { exact: true }).waitFor();
      assert.equal(practitioner.requests.filter(item => item.pathname === "/api/v1/review/queue").length, 1);
      await practitioner.page.getByRole("button", { name: "Assigned to me", exact: true }).press("Enter");
      await practitioner.page.getByText("No review items match this view.", { exact: true }).waitFor();
      await noOverflow(practitioner.page);
      report.practitionerAxe = await scanMain(practitioner.page);
      assert.deepEqual(report.practitionerAxe, []);
      await practitioner.context.close();

      const admin = await fixture(browser, "admin", 320, report);
      await signInWithAcceptanceFixture(admin.page, origin, "/admin", admin.account);
      await admin.page.getByRole("button", { name: "Console menu", exact: true }).click();
      await admin.page.getByRole("button", { name: "User management", exact: true }).click();
      const action = admin.page.getByRole("row").filter({ hasText: member.email }).getByRole("button", { name: "Deactivate", exact: true });
      await action.press("Enter");
      const dialog = admin.page.getByRole("dialog", { name: "Deactivate", exact: true });
      assert.match(await dialog.innerText(), /synthetic-member@example\.test/);
      assert.equal(await dialog.evaluate(node => getComputedStyle(node).animationName), "none");
      await admin.page.keyboard.press("Escape");
      await dialog.waitFor({ state: "hidden" });
      await action.and(admin.page.locator(":focus")).waitFor();
      await noOverflow(admin.page);
      report.adminAxe = await scanMain(admin.page);
      assert.deepEqual(report.adminAxe, []);
      await admin.context.close();

      for (const result of Object.values(report.unexpected)) assert.deepEqual(result, { errors: [], network: [] });
    } finally {
      await browser.close();
      if (evidence) {
        await mkdir(evidence, { recursive: true });
        await writeFile(path.join(evidence, `${engine}-operations.json`), JSON.stringify(report, null, 2));
      }
    }
  });
}
