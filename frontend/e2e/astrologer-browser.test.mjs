import assert from "node:assert/strict";
import { mkdir } from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";
import { chromium } from "playwright";

// Run against a local production build started with next start.
const origin = new URL(process.env.KUNDALI_ASTROLOGER_ORIGIN ?? "http://127.0.0.1:3102").origin;
const screenshotDir = process.env.KUNDALI_ASTROLOGER_SCREENSHOTS;
if (screenshotDir) await mkdir(screenshotDir, { recursive: true });
const browser = await chromium.launch();
const user = {
  id: "11111111-1111-4111-8111-111111111111", email: "reviewer@example.test",
  is_active: true, language: "en", created_at: "2026-01-01T00:00:00Z",
};
const credentials = {
  display_name: "Asha Sharma", credentials: "Ten years of traditional practice.", tradition: "Vedic Jyotish",
};
const forbidden = { detail: "Approved astrologer or administrator access required" };
const axePath = createRequire(import.meta.url).resolve("axe-core/axe.min.js");

function loginSession(account, role) {
  const exp = Math.floor(Date.now() / 1000) + 600;
  const header = Buffer.from(JSON.stringify({ alg: "HS256" })).toString("base64url");
  const payload = Buffer.from(JSON.stringify({ exp, sub: account.id, role })).toString("base64url");
  const jwt = `${header}.${payload}.signature`;
  return { authenticated: true, access_token: jwt, expires_at: exp * 1000, user: { ...account, role } };
}

async function scenario({ role, queue, apply, stats, sessionAvailable = () => true }, run) {
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, reducedMotion: "reduce" });
  const errors = [];
  const calls = [];
  let standing = role === "astrologer" ? "approved" : null;
  try {
    await context.route("**/*", (route) => (
      new URL(route.request().url()).origin === origin ? route.continue() : route.abort()
    ));
    await context.route("**/api/auth/refresh", (route) => {
      if (!role || !sessionAvailable()) return route.fulfill({ json: { authenticated: false } });
      return route.fulfill({ json: loginSession(user, role) });
    });
    await context.route("http://localhost:8000/api/v1/**", async (route) => {
      const request = route.request();
      const url = new URL(request.url());
      const endpoint = url.pathname;
      assert.ok(request.headers().authorization?.startsWith("Bearer "));
      calls.push(endpoint);
      if (endpoint === "/api/v1/review/queue") {
        assert.equal(request.method(), "GET");
        const [status, json] = typeof queue === "function" ? await queue(url) : queue;
        if (status === 200 && json && !Array.isArray(json) && Array.isArray(json.items)) {
          const limit = Number(url.searchParams.get("limit") ?? "20");
          const offset = Number(url.searchParams.get("offset") ?? "0");
          return route.fulfill({ status, json: { ...json, limit, offset } });
        }
        return route.fulfill({ status, json });
      }
      if (endpoint === "/api/v1/review/stats" && stats) {
        assert.equal(request.method(), "GET");
        assert.equal(url.search, "");
        return stats(route);
      }
      if (endpoint === "/api/v1/astrologer/application") {
        assert.equal(request.method(), "GET");
        return route.fulfill({ json: { status: standing } });
      }
      assert.equal(endpoint, "/api/v1/astrologer/apply");
      assert.equal(request.method(), "POST");
      assert.deepEqual(request.postDataJSON(), credentials);
      if (apply.status === 201) standing = "pending";
      return route.fulfill(apply);
    });
    const page = await context.newPage();
    page.on("pageerror", (error) => errors.push(error.message));
    await page.goto(`${origin}/astrologer`, { waitUntil: "domcontentloaded", timeout: 60_000 });
    await run(page, calls);
    assert.deepEqual(errors, []);
  } finally {
    await context.close();
  }
}

async function localizedScreens(page, name, headings) {
  for (const [locale, label] of [["en", "EN"], ["ne", "नेपाली"]]) {
    await page.getByRole("button", { name: label, exact: true }).click();
    await page.getByRole("heading", { name: headings[locale], exact: true }).waitFor();
    for (const width of [1440, 1280, 820, 768, 390, 375, 320]) {
      await page.setViewportSize({ width, height: width < 768 ? 812 : 900 });
      await page.evaluate(() => document.fonts.ready);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
        `${name} overflows at ${width}px in ${locale}`);
      if (screenshotDir && [1440, 390].includes(width)) {
        await page.screenshot({ path: path.join(screenshotDir, `${name}-${locale}-${width}.png`), fullPage: true });
      }
    }
  }
  await page.getByRole("button", { name: "EN", exact: true }).click();
  await page.setViewportSize({ width: 1440, height: 900 });
}

const visible = (page, text) => page.getByText(text, { exact: true }).waitFor();
const fillApplication = async (page) => {
  await page.getByLabel("Professional display name").fill(credentials.display_name);
  await page.getByLabel("Astrological tradition").fill(credentials.tradition);
  await page.getByLabel("Professional credentials").fill(credentials.credentials);
  await page.getByRole("button", { name: "Submit application" }).click();
};

try {
  await scenario({}, async (page, calls) => {
    await visible(page, "Sign in to continue");
    assert.equal(await page.getByRole("link", { name: "Sign in" }).getAttribute("href"), "/login?redirect=%2Fastrologer");
    assert.deepEqual(calls, []);
    assert.equal(await page.getByRole("button", { name: "Personal review activity" }).count(), 0);
    await localizedScreens(page, "signed-out", { en: "Sign in to continue", ne: "अगाडि बढ्न साइन इन गर्नुहोस्" });
  });

  await scenario({ role: "user", queue: [403, forbidden], apply: {
    status: 201, json: { ...credentials, user_id: user.id, status: "pending", approved_by: null, approved_at: null },
  } }, async (page) => {
    await localizedScreens(page, "restricted", { en: "Review access is restricted", ne: "समीक्षा गर्ने पहुँच सीमित छ" });
    await page.getByRole("button", { name: "Go to professional profile" }).click();
    await localizedScreens(page, "application", { en: "Apply as an astrologer", ne: "ज्योतिषीका रूपमा आवेदन दिनुहोस्" });
    await page.getByRole("button", { name: "Submit application" }).click();
    await visible(page, "Enter a name between 2 and 100 characters.");
    await fillApplication(page);
    await localizedScreens(page, "pending", { en: "Application pending approval", ne: "आवेदन स्वीकृतिको प्रतीक्षामा छ" });
    assert.equal(await page.getByText(credentials.credentials).isVisible(), true);
    assert.equal(await page.getByRole("button", { name: "Submit application" }).count(), 0);
    await page.goto(`${origin}/astrologer?view=application`);
    await visible(page, "Application pending approval");
    assert.equal(await page.getByText(credentials.credentials).count(), 0);
  });

  await scenario({ role: "user", queue: [403, forbidden], apply: {
    status: 400, json: { detail: "Application already submitted" },
  } }, async (page) => {
    await page.getByRole("button", { name: "Go to professional profile" }).click();
    await fillApplication(page);
    await visible(page, "An application already exists for this account. Check again to see its current status.");
    assert.equal(await page.getByText("Application pending approval", { exact: true }).count(), 0);
  });

  for (const role of ["astrologer", "admin"]) {
    await scenario({ role, queue: [200, { items: [], total: 0, limit: 1, offset: 0 }] }, async (page, calls) => {
      await visible(page, "Review access verified");
      await visible(page, "No review items match this view.");
      const startupCount = calls.filter(path => path === "/api/v1/review/queue").length;
      if (role === "astrologer") {
        const startup = await page.evaluate(() => {
          const scripts = performance.getEntriesByType("resource").filter(entry => new URL(entry.name).pathname.endsWith(".js"));
          return { scripts: scripts.length, encodedBytes: scripts.reduce((sum, script) => sum + script.encodedBodySize, 0), transferBytes: scripts.reduce((sum, script) => sum + script.transferSize, 0) };
        });
        console.log("Practitioner startup JavaScript", JSON.stringify(startup));
      }
      console.log(`${role} startup queue GETs: ${startupCount}`);
      assert.equal(startupCount, process.env.KUNDALI_QUEUE_BASELINE === "1" ? 2 : 1);
      if (process.env.KUNDALI_QUEUE_BASELINE !== "1") {
        await page.getByRole("button", { pressed: true, name: "Available queue" }).press("Enter");
        await visible(page, "No review items match this view.");
        assert.equal(calls.filter(path => path === "/api/v1/review/queue").length, 1);
      }
      if (role === "astrologer") {
        assert.equal(await page.getByRole("button", { name: /approve|reject|edit/i }).count(), 0);
        await localizedScreens(page, "verified", { en: "Review queue", ne: "समीक्षा सूची" });
        await visible(page, "No review items match this view.");
        await page.setViewportSize({ width: 375, height: 812 });
        await page.getByRole("button", { name: "Workspace menu" }).click();
        await page.getByRole("button", { name: "Planned features" }).click();
        await visible(page, "How review will work");
        const account = page.locator("header summary");
        await account.focus();
        await page.keyboard.press("Enter");
        await page.getByRole("button", { name: "Sign out all devices" }).click();
        await page.keyboard.press("Escape");
        assert.equal(await account.evaluate((element) => element === document.activeElement), true);
      } else {
        await visible(page, "Open Admin console");
        assert.equal(await page.getByRole("button", { name: "Personal review activity" }).count(), 0);
      }
    });
  }

  const submitted = { review_id: "11111111-1111-4111-8111-111111111119", submission_reason: "user_requested",
    status: "submitted", language: "en", evidence_scope: "chart", evidence_schema_version: 1,
    evidence_sha256: "a".repeat(64), is_assigned_to_viewer: false, assigned_at: null,
    completed_at: null, created_at: "2026-01-01T00:00:00Z" };
  const submittedRows = Array.from({ length: 21 }, (_, index) => ({
    ...submitted,
    review_id: `11111111-1111-4111-8111-${String(index + 1).padStart(12, "0")}`,
    submission_reason: index % 2 ? "user_requested" : "user_flagged",
  }));
  const pageOffsets = [];
  await scenario({ role: "astrologer", queue: (url) => {
    const offset = Number(url.searchParams.get("offset"));
    pageOffsets.push(offset);
    return [200, { items: submittedRows.slice(offset, offset + 20), total: submittedRows.length }];
  } }, async (page) => {
    await visible(page, submittedRows[0].review_id);
    await page.getByRole("button", { name: "Next", exact: true }).press("Enter");
    await visible(page, submittedRows[20].review_id);
    assert.equal(await page.getByText(submittedRows[0].review_id, { exact: true }).count(), 0);
    await page.getByRole("button", { name: "Previous", exact: true }).press("Enter");
    await visible(page, submittedRows[0].review_id);
    assert.deepEqual(pageOffsets, [0, 20, 0]);
  });
  await scenario({ role: "admin", queue: [200, { items: [submitted], total: 1 }] }, async (page) => {
    await page.getByRole("button", { name: "Inspect", exact: true }).waitFor();
    assert.equal(await page.getByRole("button", { name: "Claim", exact: true }).count(), 0);
    assert.equal(await page.getByRole("button", { name: "Release assignment", exact: true }).count(), 0);
  });

  await scenario({ role: "astrologer", queue: [403, forbidden] }, async (page) => {
    await visible(page, "We could not confirm your approval or account standing. If your review access was suspended, contact an administrator.");
    assert.equal(await page.getByRole("button", { name: "Go to professional profile" }).count(), 0);
    assert.equal(await page.getByText("Review access verified", { exact: true }).count(), 0);
  });

  let attempt = 0;
  await scenario({ role: "astrologer", queue: () => ++attempt === 1
    ? [503, { detail: "private error detail" }]
    : [200, [{ birth_date: "private test marker" }]],
  }, async (page) => {
    await visible(page, "Review access could not be checked. Try again.");
    await page.getByRole("button", { name: "Check review access" }).click();
    await visible(page, "Review access could not be checked. Try again.");
    assert.equal(attempt, 2);
    assert.equal(await page.getByText(/private error detail|private test marker/).count(), 0);
  });
  let release;
  const heldQueue = new Promise((resolve) => { release = resolve; });
  await scenario({ role: "astrologer", queue: () => heldQueue }, async (page) => {
    await page.getByRole("status").filter({ hasText: "Checking review access…" }).waitFor();
    release([401, { detail: "Expired token" }]);
    await page.getByRole("alert").filter({ hasText: "Your session could not be verified." }).waitFor();
    assert.equal(await page.getByRole("link", { name: "Sign in" }).isVisible(), true);
  });

  const openStats = (page) => page.getByRole("button", { name: "Personal review activity", exact: true }).press("Enter");
  const refreshStats = (page) => page.getByRole("button", { name: "Refresh statistics", exact: true });
  const emptyStats = { reviewed: 0, verified: 0, corrections: 0, rejected: 0, approval_rate_basis_points: null };
  const filledStats = { reviewed: 3000, verified: 1000, corrections: 1500, rejected: 500, approval_rate_basis_points: 3333 };
  const queue = [200, { items: [], total: 0 }];
  let reply = [200, filledStats];
  let releaseStats;
  let pending = new Promise((resolve) => { releaseStats = resolve; });
  let sessionAvailable = true;
  await scenario({
    role: "astrologer", queue, sessionAvailable: () => sessionAvailable,
    stats: async (route) => {
      if (pending) await pending;
      return route.fulfill({ status: reply[0], json: reply[1] });
    },
  }, async (page, calls) => {
    await visible(page, "Review access verified");
    assert.equal(calls.filter((item) => item.endsWith("/stats")).length, 0);
    await openStats(page);
    await visible(page, "Loading review statistics…");
    releaseStats();
    pending = null;
    await visible(page, "33.33%");
    await visible(page, "3,000");
    assert.ok(await page.evaluate(() => matchMedia("(prefers-reduced-motion: reduce)").matches));
    await page.addScriptTag({ path: axePath });
    const a11y = () => page.evaluate(async () => (
      await window.axe.run("main", { runOnly: ["wcag2a", "wcag2aa", "wcag21aa"] })
    ).violations.map(({ id, nodes }) => ({ id, targets: nodes.map(({ target }) => target) })));
    assert.deepEqual(await a11y(), []);
    await localizedScreens(page, "review-activity", {
      en: "Personal review activity",
      ne: "आफ्नो समीक्षा गतिविधि",
    });
    await page.getByRole("button", { name: "नेपाली", exact: true }).click();
    await page.setViewportSize({ width: 320, height: 812 });
    await visible(page, "३३.३३%");
    await visible(page, "३,०००");
    assert.equal(await page.locator("html").getAttribute("lang"), "ne");
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    assert.deepEqual(await a11y(), []);
    assert.equal(calls.filter((item) => item.endsWith("/stats")).length, 1);
    await page.getByRole("button", { name: "EN", exact: true }).click();

    for (const [fixture, expected] of [
      [emptyStats, "You have no eligible review decisions yet."],
      [{ ...emptyStats, reviewed: 1, corrections: 1, approval_rate_basis_points: 0 }, "0%"],
      [{ ...emptyStats, reviewed: 1, verified: 1, approval_rate_basis_points: 10000 }, "100%"],
      [{ ...emptyStats, reviewed: 4, verified: 3, rejected: 1, approval_rate_basis_points: 7500 }, "75%"],
    ]) {
      reply = [200, fixture];
      await refreshStats(page).press("Enter");
      await visible(page, expected);
      assert.equal(await page.getByText("Unavailable", { exact: true }).count(), fixture.reviewed ? 0 : 1);
      assert.equal(await refreshStats(page).evaluate((node) => node === document.activeElement), true);
    }
    reply = [503, { detail: "internal marker" }];
    await refreshStats(page).click();
    await page.getByRole("alert").filter({ hasText: "Could not load your review statistics" }).waitFor();
    assert.equal(await page.getByText("75%", { exact: true }).count(), 0);
    assert.equal(await page.getByText("internal marker", { exact: true }).count(), 0);
    reply = [403, forbidden];
    await refreshStats(page).click();
    await page.getByRole("alert").filter({ hasText: "Review statistics are available to approved astrologers." }).waitFor();
    assert.equal(await page.getByText("Total reviewed", { exact: true }).count(), 0);
    reply = [401, { detail: "Expired access token" }];
    await refreshStats(page).click();
    await page.getByRole("link", { name: "Sign in", exact: true }).waitFor();
    assert.equal(await page.getByText("Total reviewed", { exact: true }).count(), 0);
  });

  await scenario({
    role: "astrologer", queue, sessionAvailable: () => sessionAvailable,
    stats: (route) => route.fulfill(sessionAvailable
      ? { json: filledStats }
      : { status: 401, json: { detail: "Deactivated account" } }),
  }, async (page) => {
    await openStats(page);
    await visible(page, "33.33%");
    sessionAvailable = false;
    await refreshStats(page).click();
    await page.getByRole("link", { name: "Sign in", exact: true }).waitFor();
    assert.equal(await page.getByText("Total reviewed", { exact: true }).count(), 0);
  });

  let releaseOld;
  const oldRequest = new Promise((resolve) => { releaseOld = resolve; });
  let finishOld;
  const oldFinished = new Promise((resolve) => { finishOld = resolve; });
  const nextUser = { ...user, id: "22222222-2222-4222-8222-222222222222", email: "next@example.test" };
  await scenario({
    role: "astrologer", queue,
    stats: async (route) => {
      const token = route.request().headers().authorization.split(" ")[1];
      const subject = JSON.parse(Buffer.from(token.split(".")[1], "base64url").toString()).sub;
      if (subject === user.id) {
        await oldRequest;
        try {
          await route.fulfill({ json: filledStats });
        } finally {
          finishOld();
        }
        return;
      }
      assert.equal(subject, nextUser.id);
      return route.fulfill({ json: emptyStats });
    },
  }, async (page) => {
    const requested = page.waitForRequest((request) => request.url().endsWith("/api/v1/review/stats"));
    await openStats(page);
    await visible(page, "Loading review statistics…");
    await requested;
    await page.evaluate((session) => {
      const channel = new BroadcastChannel("kundali-auth");
      channel.postMessage({
        type: "SESSION_UPDATED", senderId: "stats-fixture", user: session.user,
        accessToken: session.access_token, expiresAtMs: session.expires_at,
      });
      channel.close();
    }, loginSession(nextUser, "astrologer"));
    try {
      await visible(page, "You have no eligible review decisions yet.");
    } finally {
      releaseOld();
    }
    await oldFinished;
    await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    assert.equal(await page.getByText("3,000", { exact: true }).count(), 0);
    assert.equal(await page.getByText("33.33%", { exact: true }).count(), 0);
  });
  console.log("Astrologer browser checks passed with mocked authentication and API routes.");
} finally {
  await browser.close();
}
