import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { test } from "node:test";
import { chromium } from "playwright";

const origin = process.env.KUNDALI_TRANSIT_TEST_ORIGIN ?? "http://127.0.0.1:3165";
const backend = process.env.KUNDALI_TRANSIT_TEST_BACKEND ?? "http://127.0.0.1:8995";
const at = "2026-01-01T00:00:00Z";
const snapshotId = "2b97cfa1-a291-45b4-a72d-2f8076067440";
const user = { id: "transit-fixture", email: "transit@example.com", role: "user", language: "en", is_active: true, created_at: at };
const profile = { id: "d7b6fc9d-01f5-4d7d-bed4-a2f2daa4e101", owner_id: user.id, label: "Synthetic transit chart",
  input_calendar: "AD", entered_date: "2000-01-01", date_ad: "2000-01-01", time_certainty: "exact",
  time_local: "12:00", latitude: 0, longitude: 0, place_name: "Synthetic", timezone: "UTC", created_at: at, updated_at: at };
const bodies = ["sun", "moon", "mars", "mercury", "jupiter", "venus", "saturn", "rahu", "ketu"];
const settings = { ayanamsha: "lahiri", node_type: "mean" };
const positions = { settings, at_utc: at, julian_day: 2461041.5, engine_version: "fixture", ephemeris_source: "mixed",
  positions: bodies.map((body, index) => ({ body, longitude: index * 30 + 15, sign_index: index,
    speed: index < 7 ? 1 : -.05, motion: index < 7 ? "direct" : "retrograde", ephemeris_source: index < 7 ? "swieph" : "moshier" })) };
const ingress = { body: "saturn", at_utc: at, event_id: "fixture-crossing", from_sign_index: 11,
  to_sign_index: 0, boundary_longitude: 0, direction: "direct", ephemeris_source: "swieph" };
const headers = { "Access-Control-Allow-Origin": origin, "Access-Control-Allow-Headers": "Authorization, Content-Type",
  "Access-Control-Allow-Methods": "GET, POST, PATCH, DELETE, OPTIONS", "Access-Control-Expose-Headers": "Location, Retry-After" };
const uuid = index => `3ae43f09-43e1-441f-9f7f-${String(index).padStart(12, "0")}`;
const label = (locale, file = `transit.${locale}`) => JSON.parse(readFileSync(new URL(`../src/i18n/${file}.json`, import.meta.url), "utf8"));

async function mock(page, { certainty = "exact", historical = false, stableMoon = false } = {}) {
  const calls = [];
  let unavailable = false;
  let ingressWait = null;
  let subscriptions = [];
  let notifications = [];
  let nextId = 500;
  const exp = Math.floor(Date.now() / 1000) + 3600;
  const encode = value => Buffer.from(JSON.stringify(value)).toString("base64url");

  await page.route(/^https?:/, route => new URL(route.request().url()).origin === origin ? route.continue() : route.abort("blockedbyclient"));
  await page.route("**/api/auth/**", route => route.fulfill({ json: {
    authenticated: true, user, expires_at: exp * 1000,
    access_token: `${encode({ alg: "HS256" })}.${encode({ sub: user.id, exp })}.sig`,
  } }));

  await page.route(`${backend}/api/v1/**`, route => {
    const request = route.request();
    const { pathname, searchParams } = new URL(request.url());
    const method = request.method();
    if (method === "OPTIONS") return route.fulfill({ status: 204, headers });
    assert.ok(request.headers().authorization);
    const json = (value, extra) => route.fulfill({ json: value, headers: { ...headers, ...extra } });
    const body = request.postDataJSON();
    calls.push({ pathname, method, body, query: Object.fromEntries(searchParams) });
    const paginate = list => {
      const limit = Number(searchParams.get("limit"));
      const offset = Number(searchParams.get("offset"));
      return json({ items: list.slice(offset, offset + limit), total: list.length, limit, offset });
    };
    if (pathname.endsWith("/profiles")) return paginate([{ ...profile, time_certainty: certainty, time_local: certainty === "unknown" ? null : profile.time_local }]);
    if (pathname.endsWith("/chart")) return json({ profile_id: profile.id, profile_updated_at: profile.updated_at, input_calendar: "AD",
      time_certainty: certainty, ...(certainty === "unknown" ? { moon: { chart_id: "moon_fixture", method: "moon-civil-window-v1", ayanamsha: "lahiri",
        utc_intervals: [], duration_seconds: 86400, ephemeris_source: "swieph", signs: { status: "uncertain", possible: [0, 1] },
        nakshatras: { status: "unavailable", possible: [] }, padas: { status: "unavailable", possible: [] } } } :
        { chart: { chart_id: "c_fixture", engine_version: "fixture", facts: [], settings: { ...settings, house_system: "whole_sign", year_days: 365.25, preset: null },
          metadata: { datetime_utc_iso: at, ephemeris_source: "swieph" } } }) }, { Location: `/api/v1/charts/${snapshotId}` });
    if (pathname.endsWith("/dasha")) return json({});
    if (pathname.endsWith("/positions")) return json({ ...positions, at_utc: searchParams.get("date") ?? at });
    if (pathname.endsWith("/upcoming")) {
      if (unavailable) return route.fulfill({ status: 503, headers: { ...headers, "Retry-After": "2" }, json: { detail: "Internal fixture detail" } });
      const respond = () => json({ settings, engine_version: "fixture", evaluated_at: at, start_utc: at, end_utc_exclusive: "2026-01-31T00:00:00Z",
        method: "ingress-v1", ephemeris_sources: { saturn: "swieph" }, events: [ingress] });
      if (ingressWait) {
        const waiting = ingressWait;
        ingressWait = null;
        waiting.started();
        return waiting.until.then(respond).catch(() => {}); // Aborted draft superseded this request.
      }
      return respond();
    }
    if (pathname.endsWith(`/charts/${snapshotId}/transits`)) {
      const make = (status, signs) => ({ status, possibilities: signs.map(reference_sign_index => ({ reference_sign_index,
        houses: bodies.map((body, i) => ({ body, house: i + 1 })) })) });
      return json({ ...positions, snapshot: { snapshot_id: snapshotId, schema_version: certainty === "unknown" ? 2 : 1, profile_revision: 1,
        is_current_profile_revision: !historical, time_certainty: certainty, ephemeris_source: "swieph",
        natal_engine_version: certainty === "unknown" ? null : "fixture", moon_window_method: certainty === "unknown" ? "moon-civil-window-v1" : null },
        house_system: "whole_sign", node_type_source: certainty === "unknown" ? "transit_default" : "snapshot", lagna_boundary_sensitive: null,
        lagna: certainty === "unknown" ? make("unavailable", []) : make(certainty === "exact" ? "established" : "conditional", [0]),
        natal_moon: certainty === "unknown" ? make(stableMoon ? "established" : "conditional", stableMoon ? [3] : [3, 4]) : make(certainty === "exact" ? "established" : "conditional", [1]),
      });
    }
    if (pathname.endsWith("/subscriptions")) return paginate(subscriptions);
    if (pathname.endsWith("/subscribe")) {
      assert.equal(body.opt_in, true);
      const record = { id: uuid(nextId++), bodies: body.bodies, event_type: body.event_type,
        snapshot_id: body.snapshot_id, enabled: true, email_enabled: false,
        email_availability: "unavailable", effective_at: at, created_at: at };
      subscriptions = [...subscriptions, record];
      return json(record);
    }
    if (pathname.includes("/subscriptions/")) {
      const row = subscriptions.find(item => pathname.endsWith(item.id));
      assert.ok(row);
      if (method === "DELETE") {
        subscriptions = subscriptions.filter(item => item !== row);
        return route.fulfill({ status: 204, headers });
      }
      Object.assign(row, body);
      return json(row);
    }
    if (pathname.endsWith("/notifications")) return paginate(notifications.filter(row => !searchParams.has("state") ||
      (Boolean(row.read_at) === (searchParams.get("state") === "read"))));
    if (pathname.includes("/notifications/")) {
      const row = notifications.find(item => pathname.endsWith(item.id));
      assert.ok(row);
      row.read_at = body.read ? at : null;
      return json(row);
    }
    return route.fulfill({ status: 404, headers });
  });
  return { calls, setUnavailable: value => { unavailable = value; }, delayIngress() {
    const until = Promise.withResolvers();
    const entry = Promise.withResolvers();
    ingressWait = { until: until.promise, started: entry.resolve };
    return { started: entry.promise, finish: until.resolve };
  }, populateInbox() {
    notifications = Array.from({ length: 21 }, (_, index) => {
      const occurred = new Date(Date.parse(at) - index * 86_400_000).toISOString();
      const station = index % 3 === 0;
      return { id: uuid(index), subscription_id: uuid(991), event: {
        ...ingress, event_id: `event-fixture-${index}`, body: station ? "saturn" : bodies[index % bodies.length],
        event_type: station ? "station_direct" : "ingress", from_sign_index: station ? 0 : 11, at_utc: occurred, settings,
      }, lagna_house: index % 2 ? 4 : null, moon_house: null, read_at: null, created_at: occurred };
    });
  } };
}

async function withPage(fn) {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, reducedMotion: "reduce", timezoneId: "Asia/Kathmandu" });
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    page.on("console", message => {
      if (message.type() === "error" && !message.text().includes("503")) errors.push(message.text());
    });
    page.on("requestfailed", request => { if (request.failure()?.errorText !== "net::ERR_ABORTED") errors.push(request.failure()?.errorText); });
    await fn(page);
    assert.deepEqual(errors, []);
  } finally { await browser.close(); }
}

async function checkWidths(page, name, capture = true) {
  for (const [width, height] of [[1440, 900], [768, 1024], [375, 812], [320, 700]]) {
    await page.setViewportSize({ width, height });
    await page.evaluate(async () => { await document.fonts.ready; });
    const overflow = await page.evaluate(() => ({ width: document.documentElement.scrollWidth, viewport: innerWidth,
      outside: [...document.querySelectorAll("main *")].filter(node => node.getBoundingClientRect().right > innerWidth + 1)
        .slice(0, 8).map(node => `${node.tagName}.${node.className}`) }));
    assert.ok(overflow.width <= overflow.viewport, `${name} at ${width}px has overflow: ${JSON.stringify(overflow)}`);
    const buttonsOutside = await page.locator("main button:visible").evaluateAll(buttons => buttons.some(button => {
      const { left, right } = button.getBoundingClientRect();
      return left < 0 || right > innerWidth;
    }));
    assert.equal(buttonsOutside, false, `${name} has a control outside ${width}px`);
    if (capture && process.env.KUNDALI_TRANSIT_SCREENSHOTS && (width === 1440 || width === 375)) {
      await page.evaluate(() => window.scrollTo(0, 0));
      await page.screenshot({ path: resolve(process.env.KUNDALI_TRANSIT_SCREENSHOTS, `${name}-${width}.png`),
        style: "nextjs-portal { display: none !important; }" });
    }
  }
}

test("bilingual transit results, time input, limits and Retry-After", { timeout: 100_000 }, () => withPage(async page => {
  const en = label("en");
  const ne = label("ne");
  const api = await mock(page);
  await page.goto(`${origin}/user/transits`, { waitUntil: "domcontentloaded", timeout: 60_000 });
  const table = page.getByRole("table", { name: en.positions });
  await table.waitFor();
  assert.equal(await table.locator("thead").evaluate(node => getComputedStyle(node).backgroundColor), "rgb(240, 228, 210)");
  assert.equal(await table.locator("tbody tr").count(), 9);
  assert.ok(await page.locator("main time[datetime]").count());
  const date = page.getByLabel(en.evaluation);
  await date.fill("2026-02-01T12:00");
  await page.getByRole("button", { name: en.evaluate, exact: true }).press("Enter");
  await table.waitFor();
  assert.equal(api.calls.filter(row => row.pathname.endsWith("/positions")).at(-1).query.date, "2026-02-01T12:00:00.000Z");
  await checkWidths(page, "transits-en");
  await page.getByRole("button", { name: "नेपाली", exact: true }).click();
  assert.equal(await page.locator("html").getAttribute("lang"), "ne");
  await page.getByRole("table", { name: ne.positions }).waitFor();
  await checkWidths(page, "transits-ne");
  await page.getByRole("button", { name: ne.upcoming, exact: true }).click();
  const search = page.getByRole("button", { name: ne.search });
  await page.getByLabel(ne.days, { exact: true }).fill("31");
  await search.click();
  await page.getByText(ne.invalidRange, { exact: true }).waitFor();
  assert.equal(api.calls.filter(row => row.pathname.endsWith("/upcoming")).length, 0);
  await page.locator('input[name="bodies"][value="sun"]').uncheck();
  await page.getByLabel(ne.start).fill("2026-01-01");
  api.setUnavailable(true);
  await search.click();
  await page.getByRole("alert").filter({ hasText: ne.busy }).waitFor();
  const retry = page.getByRole("button", { name: ne.retry, exact: true });
  assert.ok(await retry.isDisabled());
  assert.equal(await page.getByText("Internal fixture detail").count(), 0);
  api.setUnavailable(false);
  await retry.click();
  await page.getByRole("table", { name: ne.upcoming }).waitFor();
  const last = api.calls.filter(row => row.pathname.endsWith("/upcoming")).at(-1);
  assert.equal(last.query.planets.split(",").length, 8);
  assert.match(last.query.end, /^2026-02-01/);
  const pending = api.delayIngress();
  await search.click();
  await pending.started;
  await page.getByText(ne.loading, { exact: true }).waitFor();
  await page.getByLabel(ne.days, { exact: true }).fill("30");
  pending.finish();
  await page.getByText(ne.searchPrompt, { exact: true }).waitFor();
  assert.equal(await page.getByRole("table", { name: ne.upcoming }).count(), 0);
}));

for (const context of [{ certainty: "exact" }, { certainty: "approximate" }, { certainty: "unknown", historical: true }, { certainty: "unknown", stableMoon: true }]) {
  test(`saved chart overlay evidence: ${context.certainty}${context.stableMoon ? " (stable Moon)" : ""}`, { timeout: 100_000 }, () => withPage(async page => {
    const en = label("en");
    const { userWorkspace } = label("en", "en");
    const api = await mock(page, context);
    await page.goto(`${origin}/user`, { waitUntil: "domcontentloaded", timeout: 60_000 });
    await page.getByRole("button", { name: context.certainty === "unknown" ? userWorkspace.moonWindow.calculate : userWorkspace.calculateChart, exact: true }).click();
    await page.locator("main").getByRole("link", { name: label("en", "en").groundedChat.title, exact: true }).waitFor();
    await page.getByRole("navigation", { name: userWorkspace.workspaceNavigation }).getByRole("link", { name: en.title, exact: true }).click();
    await page.getByRole("button", { name: en.overlay, exact: true }).click();
    await page.getByRole("button", { name: en.loadOverlay }).click();
    await page.getByText(context.historical ? en.historical : en.current, { exact: true }).waitFor();
    if (context.certainty === "unknown") {
      assert.equal(await page.getByRole("region", { name: en.lagna }).getByRole("table").count(), 0);
      assert.equal(await page.getByRole("region", { name: en.moon }).getByRole("table").count(), context.stableMoon ? 1 : 2);
    } else {
      assert.equal(await page.getByRole("region", { name: en.lagna }).getByRole("table").count(), 1);
      await page.getByRole("region", { name: en.lagna }).getByText(en.states[context.certainty === "exact" ? "established" : "conditional"], { exact: true }).waitFor();
    }
    if (context.historical) await checkWidths(page, "historical-moon-overlay", false);
    await page.getByRole("button", { name: en.alerts, exact: true }).click();
    await page.getByText(en.noSubscriptions).waitFor();
    const scope = page.getByLabel(en.scope, { exact: true });
    assert.equal(await scope.locator('option[value="personal"]').count(), context.certainty === "exact" || context.stableMoon ? 1 : 0);
    if (context.certainty === "exact") {
      await scope.selectOption("personal");
      await page.getByLabel(en.consent).check();
      await page.getByRole("button", { name: en.create }).click();
      await page.getByText(en.saved, { exact: true }).waitFor();
      assert.equal(api.calls.find(call => call.pathname.endsWith("/subscribe")).body.snapshot_id, snapshotId);
      await checkWidths(page, "transit-preferences", false);
    }
  }));
}

test("station preferences, withdrawal and paged inbox read state", { timeout: 120_000 }, () => withPage(async page => {
  const en = label("en");
  const { userWorkspace } = label("en", "en");
  const api = await mock(page);
  await page.goto(`${origin}/user/transits`, { waitUntil: "domcontentloaded", timeout: 60_000 });
  await page.getByRole("button", { name: en.alerts, exact: true }).click();
  await page.getByText(en.noSubscriptions).waitFor();
  await page.getByLabel(en.event, { exact: true }).selectOption("station_retro");
  await page.getByRole("button", { name: en.create }).click();
  await page.getByText(en.consentRequired).waitFor();
  assert.equal(api.calls.filter(call => call.pathname.endsWith("/subscribe")).length, 0);
  await page.getByLabel(en.consent).check();
  await page.getByRole("button", { name: en.create }).click();
  const subscriptions = page.getByRole("region", { name: en.subscriptions });
  await subscriptions.getByText(en.events.station_retro, { exact: true }).waitFor();
  await subscriptions.getByText(en.emailUnavailable, { exact: true }).waitFor();
  await subscriptions.getByRole("button", { name: en.emailOn, exact: true }).click();
  await subscriptions.getByRole("alertdialog").getByRole("button", { name: en.emailOn, exact: true }).click();
  await subscriptions.getByText(en.emailSaved, { exact: true }).waitFor();
  await subscriptions.getByText(en.emailEnabled, { exact: true }).waitFor();
  await checkWidths(page, "transit-email-en");
  await subscriptions.getByRole("button", { name: en.edit }).click();
  await subscriptions.locator('input[name="bodies"][value="jupiter"]').uncheck();
  await subscriptions.getByRole("button", { name: en.save, exact: true }).click();
  const confirm = subscriptions.getByRole("alertdialog");
  await confirm.waitFor();
  await page.keyboard.press("Escape");
  await confirm.waitFor({ state: "hidden" });
  await subscriptions.getByRole("button", { name: en.save, exact: true }).click();
  await confirm.getByRole("button", { name: en.save, exact: true }).click();
  const change = async (scope, action, status) => {
    await scope.getByRole("button", { name: action, exact: true }).click();
    await scope.getByRole("alertdialog").getByRole("button", { name: action, exact: true }).click();
    await scope.getByText(status, { exact: true }).waitFor();
  };
  await change(subscriptions, en.disable, en.disabled);
  await subscriptions.getByText(en.emailEnabled, { exact: true }).waitFor();
  await change(subscriptions, en.enable, en.enabled);
  await change(subscriptions, en.emailOff, en.emailDisabled);
  assert.deepEqual(api.calls.filter(call => call.method === "PATCH").map(call => call.body),
    [{ email_enabled: true }, { bodies: ["saturn"] }, { enabled: false },
      { enabled: true }, { email_enabled: false }]);

  const menu = page.getByRole("button", { name: userWorkspace.navigationToggle, exact: true });
  const navigation = page.getByRole("navigation", { name: userWorkspace.workspaceNavigation });
  assert.equal(await menu.getAttribute("aria-expanded"), "false");
  assert.equal(await navigation.isVisible(), false);
  await menu.click();
  assert.equal(await menu.getAttribute("aria-expanded"), "true");
  await navigation.getByRole("link", { name: en.inbox, exact: true }).click();
  await page.getByText(en.noNotifications).waitFor();
  api.populateInbox();
  await page.reload({ waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: en.next }).click();
  const nextRow = page.getByRole("button", { name: new RegExp(`^${en.markRead} ·`) });
  await nextRow.waitFor();
  assert.equal(await nextRow.count(), 1);
  await nextRow.click();
  await page.getByRole("button", { name: new RegExp(`^${en.markUnread} ·`) }).waitFor();
  await page.getByLabel(en.filter, { exact: true }).selectOption("read");
  await page.getByRole("button", { name: new RegExp(`^${en.markUnread} ·`) }).click();
  await page.getByText(en.noNotifications).waitFor();
  await page.getByLabel(en.filter, { exact: true }).selectOption("unread");
  await page.getByRole("button", { name: en.next }).waitFor();
  await checkWidths(page, "notifications-en");
  await page.getByRole("button", { name: "नेपाली", exact: true }).click();
  const ne = label("ne");
  await page.getByRole("heading", { name: ne.inbox, exact: true }).waitFor();
  assert.equal(await page.locator("html").getAttribute("lang"), "ne");
  await page.getByText(ne.personal, { exact: true }).first().waitFor();
  await checkWidths(page, "notifications-ne");
  await page.getByRole("link", { name: ne.manageDelivery, exact: true }).click();
  await page.getByRole("heading", { name: ne.subscriptions, exact: true }).waitFor();
  const nepaliSubscriptions = page.getByRole("region", { name: ne.subscriptions });
  await change(nepaliSubscriptions, ne.emailOn, ne.emailEnabled);
  await checkWidths(page, "transit-email-ne");
  await change(nepaliSubscriptions, ne.delete, ne.noSubscriptions);
}));
