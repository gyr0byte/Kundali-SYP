import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { test } from "node:test";
import { chromium } from "playwright";

const origin = process.env.KUNDALI_CHAT_TEST_ORIGIN ?? "http://127.0.0.1:3114";
const snapshotId = "2b97cfa1-a291-45b4-a72d-2f8076067440";
const user = { id: "chat-browser", email: "chat-browser@example.com", role: "user", language: "en",
  is_active: true, created_at: "2026-01-01T00:00:00Z" };
const profile = { id: "2e9269c9-cba8-43eb-9cb7-4ec55964c081", owner_id: user.id,
  label: "Synthetic test profile", input_calendar: "AD", entered_date: "2015-04-25", date_ad: "2015-04-25",
  time_certainty: "approximate", time_local: "13:01:09", latitude: 0, longitude: 0,
  place_name: "Synthetic", timezone: "Etc/UTC", created_at: user.created_at, updated_at: user.created_at };
const logged = { en: "No approved source is available for this question.", ne: "यस प्रश्नका लागि स्वीकृत स्रोत उपलब्ध छैन।" };
const answer = { en: "With the approximate time, the Moon is in house five.", ne: "अनुमानित जन्मसमयअनुसार चन्द्रमा पाँचौँ भावमा छ।" };
const fixtureId = "browser-fixture@1/moon@1";
const approvedPassage = "A synthetic paraphrase — first line.\nSecond line with  two spaces.";
const citation = { citation_id: fixtureId, source_version: 1, language: "en", tier: 3,
  title: "Synthetic browser test source", attribution: "Synthetic UI fixture", author: null,
  edition: null, chapter: "2", page: "13", verse: null };
const headers = {
  "access-control-allow-origin": origin,
  "access-control-allow-headers": "Authorization, Content-Type",
  "access-control-allow-methods": "GET, POST, OPTIONS",
  "access-control-expose-headers": "Location",
};

function labels(locale) {
  return JSON.parse(readFileSync(new URL(`../src/i18n/${locale}.json`, import.meta.url), "utf8"));
}

async function mockApi(page, savedProfile = profile) {
  const requests = [];
  let signedIn = true;
  let account = user;
  const mint = () => {
    const exp = Math.floor(Date.now() / 1000) + 3600;
    const encode = (value) => Buffer.from(JSON.stringify(value)).toString("base64url");
    return { authenticated: true, user: account, expires_at: exp * 1000,
      access_token: `${encode({ alg: "HS256" })}.${encode({ sub: account.id, exp })}.sig` };
  };
  const controls = { requests, respond: null };
  await page.route(/^https?:/, (route) => new URL(route.request().url()).origin === origin
    ? route.continue() : route.abort("blockedbyclient"));
  await page.route("**/api/auth/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/refresh")) {
      return route.fulfill({ json: signedIn ? mint() : { authenticated: false } });
    }
    if (path.endsWith("/login")) {
      account = { ...user, id: "second-chat-browser", email: "second-chat-browser@example.com" };
      signedIn = true;
      return route.fulfill({ json: mint() });
    }
    assert.ok(path.endsWith("/logout"));
    signedIn = false;
    return route.fulfill({ json: { local_cookie_cleared: true, backend_logout_request_completed: true,
      backend_revocation_state: "logout_request_accepted" } });
  });
  await page.route("**/api/v1/**", (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (request.method() === "OPTIONS") return route.fulfill({ status: 204, headers });
    if (path.endsWith("/profiles")) return route.fulfill({ headers, json: {
      items: account === user ? [savedProfile] : [], total: account === user ? 1 : 0, limit: 50, offset: 0,
    } });
    if (path.endsWith("/chart")) return route.fulfill({
      headers: { ...headers, Location: `/api/v1/charts/${snapshotId}` },
      json: { profile_id: savedProfile.id, profile_updated_at: savedProfile.updated_at, input_calendar: "AD",
        time_certainty: savedProfile.time_certainty, ...(savedProfile.time_certainty === "unknown" ? {
          moon: { chart_id: "m_mock", method: "moon-civil-window-v1", ayanamsha: "lahiri", utc_intervals: [],
            duration_seconds: 86400, ephemeris_source: "swieph", signs: { status: "stable", possible: [0] },
            nakshatras: { status: "uncertain", possible: ["Ashwini", "Bharani"] }, padas: { status: "unavailable", possible: [] } },
        } : { chart: { chart_id: "c_mock", engine_version: "0.2.0", facts: [],
          settings: { ayanamsha: "lahiri", node_type: "mean", house_system: "whole_sign", year_days: 365.25, preset: null },
          metadata: { datetime_utc_iso: "2015-04-25T13:01:09Z", ephemeris_source: "swieph" },
        } }) },
    });
    if (path.endsWith("/dasha")) return route.fulfill({ headers, json: {} });
    assert.equal(path, "/api/v1/chat");
    assert.equal(request.method(), "POST");
    assert.ok(request.headers().authorization);
    const body = request.postDataJSON();
    requests.push(body);
    if (controls.respond) return controls.respond(route, body);
    const selected = body.snapshot_id === snapshotId;
    return route.fulfill({ headers, json: {
      language: body.language, outcome: selected ? "answered" : "insufficient_knowledge",
      answer: selected ? `${answer[body.language]}\n\n${approvedPassage}` : logged[body.language],
      approved_passage: selected ? approvedPassage : null,
      claims: selected ? [{ kind: "conditional_interpretation", target: { topic: "planet_in_house", planet: "Moon", house: 5 },
        text: answer[body.language], conditional: true, citation_id: fixtureId }] : [],
      citations: selected ? [citation] : [], disclaimer: null, evaluated_at: null,
      snapshot: selected ? { snapshot_id: snapshotId, time_certainty: "approximate", is_current_profile_revision: true } : null,
    } });
  });
  return controls;
}

async function openAssistantFromChart(page, workspace, chat) {
  await page.getByRole("button", { name: workspace.calculateChart, exact: true })
    .or(page.getByRole("button", { name: workspace.moonWindow.calculate, exact: true })).click();
  await page.locator("main").getByRole("link", { name: chat.title, exact: true }).click();
  const picker = page.getByLabel(chat.context, { exact: true });
  await picker.waitFor();
  assert.equal(await picker.inputValue(), snapshotId);
  return picker;
}

for (const locale of ["en", "ne"]) {
  test(`bilingual chat interaction and responsive layout (${locale})`, { timeout: 90_000 }, async () => {
    const { groundedChat: chat, userWorkspace: workspace } = labels(locale);
    const browser = await chromium.launch();
    try {
      const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, hasTouch: locale === "ne",
        reducedMotion: "reduce" });
      const errors = [];
      page.on("pageerror", (error) => errors.push(error.message));
      page.on("console", (message) => { if (message.type() === "error") errors.push(message.text()); });
      page.on("requestfailed", (request) => { if (request.failure()?.errorText !== "net::ERR_ABORTED") errors.push(request.failure()?.errorText); });
      const { requests } = await mockApi(page);
      await page.goto(origin + "/user/assistant", { waitUntil: "domcontentloaded" });
      const english = labels("en").groundedChat;
      await page.getByLabel(english.question, { exact: true }).waitFor();
      if (locale === "ne") await page.getByRole("button", { name: "नेपाली", exact: true }).click();
      const composer = page.getByLabel(chat.question, { exact: true });
      await page.getByRole("button", { name: chat.generalQuestions[0], exact: true }).click();
      assert.equal(await composer.inputValue(), chat.generalQuestions[0]);
      await composer.press("Shift+Enter");
      assert.ok((await composer.inputValue()).includes("\n"));
      await composer.press("Enter");
      await page.getByText(logged[locale], { exact: true }).waitFor();
      await page.getByText(chat.nextSteps.insufficient_knowledge, { exact: true }).waitFor();
      assert.deepEqual(requests[0], { question: chat.generalQuestions[0], language: locale });
      await page.getByRole("link", { name: chat.addChart, exact: true }).click();
      await openAssistantFromChart(page, workspace, chat);
      await page.getByRole("button", { name: chat.chartQuestions[0], exact: true }).click();
      if (locale === "ne") await page.getByRole("button", { name: chat.send, exact: true }).tap();
      else await composer.press("Enter");
      await page.getByText(answer[locale], { exact: true }).waitFor();
      const passage = page.locator('p[lang="en"]').filter({ hasText: "A synthetic paraphrase" });
      assert.equal(await passage.textContent(), approvedPassage);
      const response = passage.locator("../..");
      assert.equal(await response.getAttribute("lang"), locale);
      assert.equal(await page.locator("html").getAttribute("lang"), locale);
      assert.equal(await response.getByText(answer[locale], { exact: true }).count(), 1);
      await response.getByText(`${chat.paraphrase} · ${chat.sourceLanguage} ${chat.sourceLanguages.en}`, { exact: true }).waitFor();
      assert.deepEqual(requests[1], { question: chat.chartQuestions[0], language: locale, snapshot_id: snapshotId });
      await page.getByText(chat.conditional, { exact: true }).waitFor();
      await page.getByText(chat.sources, { exact: true }).focus();
      await page.keyboard.press("Enter");
      await page.getByText(citation.title, { exact: true }).waitFor();

      for (const [width, height] of [[1440, 900], [768, 1024], [375, 812], [320, 700]]) {
        await page.setViewportSize({ width, height });
        await page.evaluate(() => document.fonts.ready);
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, `${locale} ${width}`);
        await composer.focus();
        const bounds = await composer.boundingBox();
        assert.ok(bounds && bounds.x >= 0 && bounds.x + bounds.width <= width);
        await composer.blur();
        await page.evaluate(() => window.scrollTo(0, 0));
        if (process.env.KUNDALI_CHAT_SCREENSHOTS) {
          await page.screenshot({ path: resolve(process.env.KUNDALI_CHAT_SCREENSHOTS, `assistant-${locale}-${width}.png`), fullPage: true });
        }
      }
      await page.setViewportSize({ width: 375, height: 410 });
      await composer.fill("<em>literal</em>");
      const send = page.getByRole("button", { name: chat.send, exact: true });
      await send.scrollIntoViewIfNeeded();
      assert.ok(await send.evaluate((button) => button.getBoundingClientRect().height >= 44));
      await send.click();
      await page.locator("main ol").getByText("<em>literal</em>", { exact: true }).waitFor();
      assert.equal(await page.locator("main ol em").count(), 0);
      await page.getByRole("button", { name: chat.clear, exact: true }).click();
      await page.getByRole("button", { name: chat.chartQuestions[0], exact: true }).waitFor();
      assert.equal(await page.getByText(answer[locale], { exact: false }).count(), 0);
      assert.deepEqual(errors, []);
    } finally {
      await browser.close();
    }
  });
}

test("pending context, rate limit, network failure, timeout, and account isolation", { timeout: 90_000 }, async () => {
  const { groundedChat: chat, userWorkspace: workspace } = labels("en");
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage();
    const controls = await mockApi(page);
    await page.goto(origin + "/user", { waitUntil: "domcontentloaded" });
    const picker = await openAssistantFromChart(page, workspace, chat);
    const composer = page.getByLabel(chat.question, { exact: true });
    const older = "Prior account's private fixture question";
    const [started, settled] = [Promise.withResolvers(), Promise.withResolvers()];
    const release = Promise.withResolvers();
    controls.respond = async (route) => {
      started.resolve();
      await release.promise;
      await route.fulfill({ headers, json: { language: "en", outcome: "insufficient_knowledge",
        answer: "Stale reply", claims: [], citations: [], disclaimer: null, evaluated_at: null, snapshot: null } }).catch(() => {});
      settled.resolve();
    };
    await composer.fill(older);
    await composer.press("Enter");
    await started.promise;
    await page.getByRole("button", { name: chat.sending, exact: true }).waitFor();
    await composer.press("Enter");
    await picker.selectOption("");
    release.resolve();
    await settled.promise;
    await composer.fill("What is the Moon?");
    controls.respond = (route) => route.fulfill({ status: 429, headers, json: { detail: "hidden detail" } });
    await composer.press("Enter");
    await page.getByRole("alert").filter({ hasText: chat.errors.rateLimit }).waitFor();
    assert.equal(controls.requests.length, 2);
    assert.equal(await page.getByText("Stale reply", { exact: true }).count(), 0);
    assert.equal(await composer.inputValue(), "What is the Moon?");
    controls.respond = (route) => route.abort("failed");
    await composer.press("Enter");
    await page.getByRole("alert").filter({ hasText: chat.errors.network }).waitFor();

    const timeoutStarted = Promise.withResolvers();
    const timeoutRelease = Promise.withResolvers();
    await page.clock.install();
    controls.respond = async (route) => {
      timeoutStarted.resolve();
      await timeoutRelease.promise;
      await route.abort("aborted").catch(() => {});
    };
    await composer.press("Enter");
    await timeoutStarted.promise;
    await page.clock.fastForward(15_100);
    await page.getByRole("alert").filter({ hasText: chat.errors.timeout }).waitFor();
    timeoutRelease.resolve();
    controls.respond = null;
    await composer.press("Enter");
    await page.getByText(logged.en, { exact: true }).waitFor();

    const logoutStarted = Promise.withResolvers();
    const logoutRelease = Promise.withResolvers();
    controls.respond = async (route) => {
      logoutStarted.resolve();
      await logoutRelease.promise;
      await route.abort("aborted").catch(() => {});
    };
    await composer.fill(older);
    await composer.press("Enter");
    await logoutStarted.promise;
    await page.locator("summary").filter({ hasText: workspace.accountMenu }).click();
    await page.getByRole("button", { name: workspace.signOutButton, exact: true }).click();
    await composer.waitFor({ state: "detached" });
    logoutRelease.resolve();
    await page.locator('main a[href*="/login?"]').click();
    await page.locator("#login-email").fill("second-chat-browser@example.com");
    await page.locator("#login-password").fill("synthetic-password");
    await page.locator("form button[type=submit]").click();
    await page.waitForURL(origin + "/user/assistant");
    await composer.waitFor();
    assert.equal(await composer.inputValue(), "");
    assert.equal(await picker.locator("option").count(), 1);
    assert.equal(await page.getByText(logged.en, { exact: true }).count(), 0);
    assert.equal(await page.evaluate((needle) => [localStorage, sessionStorage].some((store) =>
      Object.values(store).some((value) => value.includes(needle) || value.includes("What is the Moon?"))), older), false);
  } finally {
    await browser.close();
  }
});

test("unknown-time chart offers general suggestions and preserves backend abstentions", { timeout: 60_000 }, async () => {
  const { groundedChat: chat, userWorkspace: workspace } = labels("ne");
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ viewport: { width: 375, height: 812 }, hasTouch: true });
    const controls = await mockApi(page, { ...profile, time_certainty: "unknown", time_local: null });
    await page.goto(origin + "/user", { waitUntil: "domcontentloaded" });
    await page.getByRole("button", { name: "नेपाली", exact: true }).click();
    await openAssistantFromChart(page, workspace, chat);
    await page.getByText(chat.tipsUnknown, { exact: true }).waitFor();
    assert.equal(await page.getByRole("button", { name: chat.chartQuestions[0], exact: true }).count(), 0);
    assert.equal(await page.getByRole("button", { name: chat.chartQuestions[3], exact: true }).count(), 0);
    await page.getByRole("button", { name: chat.generalQuestions[0], exact: true }).waitFor();
    const composer = page.getByLabel(chat.question, { exact: true });
    const abstention = "जन्मसमय थाहा नभएकाले यो जानकारी दिन मिल्दैन।";
    controls.respond = (route, body) => route.fulfill({ headers, json: {
      language: body.language, outcome: "uncertain_birth_time", answer: abstention, claims: [], citations: [],
      disclaimer: null, evaluated_at: null,
      snapshot: { snapshot_id: snapshotId, time_certainty: "unknown", is_current_profile_revision: true },
    } });
    await composer.fill(chat.chartQuestions[0]);
    await page.getByRole("button", { name: chat.send, exact: true }).tap();
    await page.getByText(abstention, { exact: true }).waitFor();
    assert.equal(controls.requests[0].snapshot_id, snapshotId);
    assert.equal(await page.getByText(chat.sources, { exact: true }).count(), 0);
  } finally {
    await browser.close();
  }
});
