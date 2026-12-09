import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { readFile } from "node:fs/promises";
import { resolve } from "node:path";
import { createRequire } from "node:module";
import { test } from "node:test";
import { chromium } from "playwright";

const origin = process.env.KUNDALI_CONNECTED_ORIGIN;
const api = process.env.KUNDALI_CONNECTED_API;
const pin = process.env.KUNDALI_CONNECTED_PIN;
const evidence = process.env.KUNDALI_CONNECTED_EVIDENCE;

test("connected local 20.2 account, chart and privacy journey", { timeout: 360_000, skip: !origin }, async () => {
  assert.equal(origin, "https://localhost:3174");
  assert.equal(api, "https://localhost:8996/api/v1");
  assert.match(pin, /^[A-Za-z0-9+/]{43}=$/);
  const browser = await chromium.launch({ args: [
    `--ignore-certificate-errors-spki-list=${pin}`,
    "--host-resolver-rules=MAP localhost 127.0.0.1",
    "--no-proxy-server",
  ] });
  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, reducedMotion: "reduce" });
    const page = await context.newPage();
    const email = `academic-${randomUUID()}@example.com`;
    const firstPassword = `Synthetic 1 ${randomUUID()}!`;
    const secondPassword = `Synthetic 2 ${randomUUID()}!`;
    const csrf = { Origin: origin, "X-Kundali-CSRF": "1" };
    function expect(response, status, phase) {
      assert.equal(response.status(), status, phase);
    }
    async function navigate(path) {
      const response = await page.goto(`${origin}${path}`, { waitUntil: "domcontentloaded" });
      expect(response, 200, `open ${path.split("?")[0]}`);
    }
    async function login(password) {
      await navigate("/login?redirect=/user/history");
      await page.locator("#login-email").fill(email);
      await page.locator("#login-password").fill(password);
      const exchange = page.waitForResponse(response => response.url() === `${origin}/api/auth/login`);
      await page.locator("form button[type=submit]").click();
      const response = await exchange;
      expect(response, 200, "browser login");
      const token = (await response.json()).access_token;
      assert.equal(typeof token, "string");
      const refreshCookie = (await context.cookies(`${origin}/api/auth/refresh`))
        .find(cookie => cookie.name === "kundali_refresh_token");
      assert.ok(refreshCookie?.httpOnly && refreshCookie.secure, "production refresh cookie protection");
      await page.waitForURL(`${origin}/user/history`);
      return { Authorization: `Bearer ${token}` };
    }

    const registration = await context.request.post(`${origin}/api/auth/register`, {
      headers: csrf, data: { email, password: firstPassword },
    });
    expect(registration, 201, "registration");
    let authorization = await login(firstPassword);
    const passwordChange = await context.request.post(`${origin}/api/auth/change-password`, {
      headers: { ...csrf, ...authorization }, data: { old_password: firstPassword, new_password: secondPassword },
    });
    expect(passwordChange, 204, "authenticated password change");
    authorization = await login(secondPassword);

    const profile = await context.request.post(`${api}/profiles`, { headers: authorization, data: {
      label: "Synthetic chart for milestone acceptance",
      input_calendar: "AD", entered_date: "2006-08-02", time_certainty: "exact", time_local: "14:30",
      place_name: "Kathmandu", latitude: 27.7172, longitude: 85.324, timezone: "Asia/Kathmandu",
    } });
    expect(profile, 201, "create synthetic birth profile");
    const profilePath = `${api}/profiles/${(await profile.json()).id}`;
    const calculated = await context.request.post(`${profilePath}/chart`, {
      headers: authorization, data: { ayanamsha: "lahiri" },
    });
    expect(calculated, 200, "calculate first chart");
    const initialSnapshot = calculated.headers().location.split("/").at(-1);
    expect(await context.request.patch(profilePath, {
      headers: authorization, data: { time_local: "14:45" },
    }), 200, "revise synthetic birth time");
    expect(await context.request.post(`${profilePath}/chart`, {
      headers: authorization, data: { ayanamsha: "raman" },
    }), 200, "calculate second chart");

    expect(await page.reload({ waitUntil: "domcontentloaded" }), 200, "reload history");
    const main = page.getByRole("main");
    await main.getByText(/Historical revision/).waitFor();
    const historical = main.getByRole("listitem").filter({ hasText: "Historical revision" });
    await historical.getByRole("button", { name: "Reopen" }).click();
    const reopened = main.getByRole("article", { name: "Saved calculation" });
    await reopened.getByText(/Historical revision/).waitFor();
    await reopened.getByText(/Traditional sign classifications/).waitFor();
    const dignity = await context.request.get(`${api}/charts/${initialSnapshot}/dignity`, { headers: authorization });
    expect(dignity, 200, "derive dignity for historical snapshot");
    assert.equal((await dignity.json()).placements.length, 9);
    for (const [button, name] of [["Download PNG", "connected-chart.png"], ["Download PDF", "connected-chart.pdf"]]) {
      const pending = page.waitForEvent("download");
      await reopened.getByRole("button", { name: button, exact: true }).click();
      const download = await pending;
      assert.equal(await download.failure(), null);
      await download.saveAs(resolve(evidence, "exports", name));
    }
    await main.getByRole("button", { name: "Back to saved charts" }).click();
    const current = main.getByRole("listitem").filter({ hasText: "Current revision" });
    for (const snapshot of [historical, current]) {
      await snapshot.getByRole("button", { name: "Select for comparison", exact: true }).click();
      await snapshot.getByRole("button", { name: "Remove from comparison", exact: true }).waitFor();
    }
    await main.getByRole("button", { name: "Compare selected charts" }).click();
    await main.getByRole("heading", { name: "Placement differences" }).waitFor();
    const axe = createRequire(import.meta.url).resolve("axe-core/axe.min.js");
    await page.addScriptTag({ path: axe });
    const violations = await page.evaluate(async () => (await window.axe.run("main", {
      runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"],
    })).violations.map(({ id }) => id));
    assert.deepEqual(violations, [], "history comparison targeted accessibility scan");
    await page.screenshot({ path: resolve(evidence, "screenshots", "connected-history.png"), fullPage: true });

    expect(await context.request.get(`${api}/charts/${initialSnapshot}/dasha`, { headers: authorization }), 200, "historical Dasha");
    expect(await context.request.get(`${api}/transits/positions?date=2026-12-09T00:00:00Z`, { headers: authorization }), 200, "transit positions");
    const subscription = await context.request.post(`${api}/alerts/subscribe`, {
      headers: authorization, data: { bodies: ["sun"], opt_in: true },
    });
    expect(subscription, 201, "transit subscription");
    const subscriptionPath = `${api}/alerts/subscriptions/${(await subscription.json()).id}`;
    await navigate("/user/transits");
    const transit = createRequire(import.meta.url)("../src/i18n/transit.en.json");
    await page.getByRole("button", { name: transit.alerts, exact: true }).click();
    const subscriptions = page.getByRole("region", { name: transit.subscriptions });
    await subscriptions.getByText(transit.emailDisabled, { exact: true }).waitFor();
    await subscriptions.getByText(transit.emailSimulation, { exact: true }).waitFor();
    await subscriptions.getByRole("button", { name: transit.emailOn, exact: true }).click();
    const consent = page.waitForResponse(response => response.url() === subscriptionPath && response.request().method() === "PATCH");
    await subscriptions.getByRole("alertdialog").getByRole("button", { name: transit.emailOn, exact: true }).click();
    expect(await consent, 200, "transit email consent");
    await subscriptions.getByText(transit.emailEnabled, { exact: true }).waitFor();
    await navigate("/user/assistant");
    await page.getByRole("main").getByRole("heading", { name: "Grounded Assistant", exact: true }).waitFor();
    await navigate("/privacy");
    const privacy = createRequire(import.meta.url)("../src/i18n/privacy.en.json");
    const archive = page.waitForEvent("download");
    await page.getByRole("button", { name: privacy.exportAction, exact: true }).click();
    const localArchive = await archive;
    assert.equal(localArchive.suggestedFilename(), "kundali-account-export.json");
    const contents = JSON.parse(await readFile(await localArchive.path(), "utf8"));
    assert.equal(contents.chart_snapshots.length, 2);
    assert.equal(contents.transit_subscriptions[0].email_enabled, true);
    await localArchive.delete();
    await page.getByRole("button", { name: privacy.openDelete, exact: true }).click();
    const dialog = page.getByRole("dialog", { name: privacy.dialogTitle });
    await dialog.getByRole("checkbox", { name: privacy.confirm }).check();
    await dialog.getByLabel(privacy.password).fill(secondPassword);
    const erasure = page.waitForResponse(response => response.url() === `${origin}/api/auth/account`);
    await dialog.getByRole("button", { name: privacy.deleteAction, exact: true }).click();
    expect(await erasure, 204, "confirmed synthetic account erasure");
    await page.waitForURL(`${origin}/account-deleted?lang=en`);
    await page.getByRole("heading", { name: privacy.deletedTitle }).waitFor();
    expect(await context.request.get(`${api}/charts/${initialSnapshot}`, { headers: authorization }), 401, "erased session cannot read chart");
  } finally {
    await browser.close();
  }
});
