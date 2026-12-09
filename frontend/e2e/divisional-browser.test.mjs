import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { join } from "node:path";
import { test } from "node:test";
import { chromium, firefox, webkit } from "playwright";
import { signInWithAcceptanceFixture } from "./acceptance-fixtures.mjs";

const origin = process.env.KUNDALI_DIVISIONAL_ORIGIN;
const api = process.env.KUNDALI_DIVISIONAL_API;
const evidence = process.env.KUNDALI_DIVISIONAL_SCREENSHOTS;
const divisions = (process.env.KUNDALI_DIVISIONAL_VIEWS ?? "d9").split(",");
const engineName = process.env.KUNDALI_DIVISIONAL_ENGINE ?? "chromium";
const engine = { chromium, firefox, webkit }[engineName];
const fixturePassword = "Acceptance fixture password 2026.";
const dictionary = (name, locale) => JSON.parse(
  readFileSync(new URL(`../src/i18n/${name ? name + "." : ""}${locale}.json`, import.meta.url), "utf8"),
);

async function loginFixture(request, locale) {
  const email = `divisional-${locale}@example.com`;
  const response = await request.post(api + "/auth/login", { data: { email, password: fixturePassword } });
  assert.equal(response.status(), 200);
  const { access_token } = await response.json();
  const headers = { Authorization: `Bearer ${access_token}` };
  const me = await request.get(api + "/me", { headers });
  assert.equal(me.status(), 200);
  const expires_at = JSON.parse(Buffer.from(access_token.split(".")[1], "base64url")).exp * 1000;
  return { session: { authenticated: true, user: await me.json(), access_token, expires_at }, headers };
}

async function createProfile(request, headers, label, certainty) {
  const created = await request.post(api + "/profiles", { headers, data: {
    label, input_calendar: "AD", entered_date: "2006-08-02", time_certainty: certainty,
    time_local: certainty === "unknown" ? null : "14:30", place_name: "Kathmandu",
    latitude: 27.7172, longitude: 85.324, timezone: "Asia/Kathmandu",
  } });
  assert.equal(created.status(), 201);
  return (await created.json()).id;
}

async function calculateThroughWorkspace(page, main, labels, url, moon = false) {
  const response = page.waitForResponse(result => result.url() === url && result.request().method() === "POST");
  await main.getByRole("button", { exact: true, name: moon ? labels.moonWindow.calculate : labels.calculateChart }).click();
  const saved = await response;
  assert.equal(saved.status(), 200);
  const location = saved.headers().location;
  assert.ok(location);
  return location;
}

test(`${engineName}: saved divisional charts, localized layouts, natal export isolation and owner switch`,
  { timeout: 210_000, skip: !origin || !api }, async () => {
    assert.ok(new URL(origin).hostname === "127.0.0.1" && new URL(api).hostname === "127.0.0.1");
    const browser = await engine.launch();
    try {
      const locales = engineName === "chromium" ? ["en", "ne"] : engineName === "webkit" ? ["ne"] : ["en"];
      for (const locale of locales) {
        const labels = dictionary("", locale).userWorkspace;
        const t = dictionary("divisional", locale);
        const history = dictionary("history", locale);
        const downloads = dictionary("chart-export", locale);
        const context = await browser.newContext({
          viewport: { width: locale === "ne" ? 390 : 1440, height: 960 },
          locale, reducedMotion: "reduce", acceptDownloads: true,
        });
        const owner = await loginFixture(context.request, locale);
        const label = `Synthetic ${engineName} ${divisions.join("-")} ${locale} ${randomUUID().slice(0, 8)}`;
        const profile = await createProfile(
          context.request, owner.headers, label, locale === "ne" ? "approximate" : "exact",
        );
        let session = null;
        let nextSession = owner.session;
        // Local session transport only. The profiles, snapshot and derivation use the real backend.
        await context.route("**/api/auth/refresh", route => route.fulfill({
          json: session ?? { authenticated: false },
        }));
        await context.route("**/api/auth/login", route => {
          assert.equal(route.request().postDataJSON().email, nextSession.user.email);
          session = nextSession;
          return route.fulfill({ json: session });
        });

        const page = await context.newPage();
        page.setDefaultTimeout(20_000);
        const pageErrors = [];
        page.on("pageerror", error => pageErrors.push(error.message));
        await signInWithAcceptanceFixture(page, origin, "/user", owner.session.user);
        if (locale === "ne") await page.getByRole("button", { name: "नेपाली", exact: true }).click();
        const main = page.getByRole("main");
        await main.locator("#active-profile-select").selectOption(profile);
        const snapshot = await calculateThroughWorkspace(page, main, labels, api + `/profiles/${profile}/chart`);
        const selector = main.getByRole("group", { name: t.chartType });
        await selector.getByRole("button", { name: t.d1 }).waitFor();
        await page.addScriptTag({ path: createRequire(import.meta.url).resolve("axe-core/axe.min.js") });
        for (const [index, division] of divisions.entries()) {
          await selector.getByRole("button", { name: t[division], exact: true }).click();
          const region = main.getByRole("region", { name: t[division], exact: true });
          const layout = region.getByRole("group", { name: t.layout });
          const stack = region.locator("..");
          if (index > 0) {
            assert.equal(await layout.getByRole("button", { name: labels.southLabel }).getAttribute("aria-pressed"), "true");
          }
          for (const [style, name] of [["north", labels.northLabel], ["south", labels.southLabel]]) {
            await layout.getByRole("button", { name, exact: true }).click();
            const svg = region.getByRole("group", { name: `${t[division]} — ${name}`, exact: true });
            await svg.waitFor();
            assert.equal(await svg.locator("g[role=button]").count(), 12);
            assert.doesNotMatch(await svg.textContent(), /°/);
            assert.equal(await stack.getByRole("row").count(), 11);
            assert.equal(await main.getByRole("button", { name: downloads.png, exact: true }).count(), 0);
            if (locale === "ne") await region.getByText(t.approximate, { exact: true }).waitFor();
            if (evidence) {
              await stack.screenshot({ path: join(evidence, `${engineName}-${division}-${locale}-${style}.png`) });
            }
          }
          const findings = await stack.evaluate(async node => (await window.axe.run(node, {
            runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] },
          })).violations.map(({ id, nodes }) => ({ id, targets: nodes.map(node => node.target) })));
          assert.deepEqual(findings, []);
          assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), true);
        }
        if (locale === "ne") {
          await page.setViewportSize({ width: 320, height: 900 });
          assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), true);
          await page.setViewportSize({ width: 390, height: 960 });
        }
        if (engineName === "chromium" && locale === "en") {
          await main.locator('a[href="/user/assistant"]').click();
          const chartContext = main.locator("#chat-chart");
          await chartContext.waitFor();
          assert.deepEqual(await chartContext.locator("option").evaluateAll(options =>
            options.map(option => option.value)), ["", snapshot.split("/").at(-1)]);
          await page.goBack();
        }

        await selector.getByRole("button", { name: t.d1, exact: true }).click();
        await main.getByRole("group", { name: `${labels.chartSectionTitle} — ${labels.southLabel}`, exact: true }).waitFor();
        for (const [format, label] of [["png", downloads.png], ["pdf", downloads.pdf]]) {
          await main.getByRole("button", { name: label, exact: true }).waitFor();
          if (engineName === "chromium" && locale === "en") {
            const [download] = await Promise.all([
              page.waitForEvent("download"), main.getByRole("button", { name: label, exact: true }).click(),
            ]);
            assert.equal(download.suggestedFilename(), `kundali-chart-south.${format}`);
            const content = readFileSync(await download.path());
            assert.equal(format === "pdf" ? content.subarray(0, 5).toString() : content.subarray(1, 4).toString(),
              format === "pdf" ? "%PDF-" : "PNG");
          }
        }

        if (engineName === "chromium" && locale === "en") {
          const profileUrl = api + `/profiles/${profile}`;
          const updated = await context.request.patch(profileUrl, {
            headers: owner.headers, data: { time_certainty: "unknown", time_local: null },
          });
          assert.equal(updated.status(), 200);
          await page.reload();
          await main.locator("#active-profile-select").selectOption(profile);
          await calculateThroughWorkspace(page, main, labels, profileUrl + "/chart", true);
          for (const division of divisions) {
            await selector.getByRole("button", { name: t[division], exact: true }).click();
            const limited = main.getByRole("region", { name: t[division], exact: true });
            await limited.getByText(t.moonOnly, { exact: true }).waitFor();
            assert.equal(await limited.locator("svg").count(), 0);
            assert.equal(await limited.locator("..").getByRole("row").count(), 2);
          }

          await page.goto(origin + "/user/history");
          const historic = main.getByRole("listitem").filter({ hasText: history.historical }).filter({
            has: page.getByRole("heading", { name: label, exact: true }),
          });
          await historic.getByRole("button", { name: history.open, exact: true }).click();
          const division = divisions.at(-1);
          await selector.getByRole("button", { name: t[division], exact: true }).click();
          await main.getByRole("group", { name: `${t[division]} — ${labels.northLabel}`, exact: true }).waitFor();
          await selector.getByRole("button", { name: t.d1, exact: true }).click();

          const pending = Promise.withResolvers();
          const release = Promise.withResolvers();
          const divisionUrl = new URL(snapshot + `/divisions/${division}`, api).href;
          await page.evaluate(endpoint => {
            const originalFetch = window.fetch;
            window.fetch = function (input, init) {
              if (String(input) === endpoint) {
                init?.signal?.addEventListener("abort", () => { document.documentElement.dataset.divisionAborted = "yes"; });
              }
              return originalFetch.call(this, input, init);
            };
          }, divisionUrl);
          await page.route(divisionUrl, async route => {
            if (route.request().method() === "OPTIONS") return route.continue();
            pending.resolve();
            await release.promise;
            await route.abort().catch(() => {});
          });
          try {
            await selector.getByRole("button", { name: t[division], exact: true }).click();
            await pending.promise;
            const peer = await loginFixture(context.request, "other");
            nextSession = peer.session;
            session = null;
            const peerTab = await context.newPage();
            await signInWithAcceptanceFixture(peerTab, origin, "/user/history", peer.session.user);
            await page.waitForFunction(() => document.documentElement.dataset.divisionAborted === "yes");
            await main.getByText(history.empty, { exact: true }).waitFor();
            assert.equal(await selector.count(), 0);
            assert.equal((await context.request.get(divisionUrl, { headers: peer.headers })).status(), 404);
          } finally {
            release.resolve();
          }
        }
        assert.deepEqual(pageErrors, []);
        await context.close();
      }
    } finally {
      await browser.close();
    }
  });
