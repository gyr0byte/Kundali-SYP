import { chromium } from "playwright";
import assert from "node:assert/strict";
import path from "node:path";
import { readFile } from "node:fs/promises";

const web = "http://127.0.0.1:3195";
const api = "http://127.0.0.1:8420";
const password = process.env.KUNDALI_SYNTHETIC_QUALITY_PASSWORD;
const artifacts = process.env.KUNDALI_QUALITY_ARTIFACTS;
delete process.env.KUNDALI_SYNTHETIC_QUALITY_PASSWORD;
assert.ok(password && artifacts?.startsWith("D:"));

async function login(browser, role, destination) {
  const context = await browser.newContext({ viewport: { width: 1366, height: 900 }, reducedMotion: "reduce" });
  await context.route("**/*", (route) => [web, api].includes(new URL(route.request().url()).origin) ? route.continue() : route.abort());
  const page = await context.newPage();
  page.setDefaultTimeout(45_000);
  await page.goto(`${web}/login?redirect=${encodeURIComponent(destination)}`, { timeout: 85_000 });
  await page.locator("#login-email").fill(`quality-${role}@example.com`);
  await page.locator("#login-password").fill(password);
  await page.locator('form button[type="submit"]').click();
  await page.waitForURL((url) => url.pathname === destination, { timeout: 85_000 });
  return page;
}

async function main() {
  const browser = await chromium.launch();
  try {
    const user = await login(browser, "browser", "/user/assistant");
    await user.locator("#chat-question").fill("What is Moon?");
    await user.locator("form").filter({ has: user.locator("#chat-question") }).locator('button[type="submit"]').click();
    await user.getByRole("button", { name: "Optional review of this sampled answer" }).click();
    const form = user.locator(".chat-review-form");
    await form.getByRole("checkbox").check();
    const saved = user.waitForResponse((res) => res.request().method() === "POST" && res.url().endsWith("/api/v1/reviews"));
    await form.locator('button[type="button"]').last().click();
    assert.equal((await saved).status(), 201);
    await user.locator(".chat-receipt").waitFor();
    console.log("Sampled Assistant claim required explicit browser consent and created one ordinary review.");

    const admin = await login(browser, "admin", "/admin");
    const words = JSON.parse(await readFile(new URL("../src/i18n/admin.en.json", import.meta.url), "utf8"));
    await admin.getByRole("button", { name: words.aiQuality, exact: true }).click();
    const english = admin.locator('section[aria-label="Operational quality"]');
    await english.getByText("Synthetic demonstration data", { exact: true }).waitFor();
    await english.getByRole("row").filter({ hasText: "Completed Assistant requests" }).getByRole("cell").first().waitFor();
    const p95 = english.getByRole("row").filter({ hasText: "Server time p95 upper bound" }).getByRole("cell").first();
    assert.match(await p95.innerText(), /^≤ \d/);
    assert.equal(await english.getByRole("region", { name: "Daily trend (UTC)" }).locator("tbody tr").count(), 7);
    await english.screenshot({ path: path.join(artifacts, "operations-en.png") });
    await english.getByRole("button", { name: "30 days", exact: true }).click();
    await english.getByRole("region", { name: "Daily trend (UTC)" }).locator("tbody tr").last().waitFor();
    assert.equal(await english.getByRole("region", { name: "Daily trend (UTC)" }).locator("tbody tr").count(), 30);
    await english.getByRole("combobox").selectOption("agreements");
    await admin.getByRole("button", { name: "नेपाली", exact: true }).click();
    const nepali = admin.locator('section[aria-label="सञ्चालनको गुणस्तर"]');
    await nepali.getByText("कृत्रिम प्रदर्शन तथ्याङ्क", { exact: true }).waitFor();
    await nepali.getByRole("button", { name: "७ दिन" }).click();
    await nepali.getByRole("region", { name: "दैनिक प्रवृत्ति (UTC)" }).locator("tbody tr").last().waitFor();
    await nepali.screenshot({ path: path.join(artifacts, "operations-ne.png") });

    const labels = JSON.parse(await readFile(new URL("../src/i18n/admin.ne.json", import.meta.url), "utf8"));
    await admin.getByRole("button", { name: labels.moderation, exact: true }).click();
    const signals = admin.getByRole("region", { name: "स्वचालित मोडरेसन सङ्केत" });
    const triage = admin.waitForResponse((res) => res.request().method() === "POST" && res.url().endsWith("/quality-operations/signals"));
    await signals.getByRole("button", { name: "थप जाँचमा पठाउनुहोस्" }).first().click();
    assert.equal((await triage).status(), 204);
    await signals.getByText("सङ्केतको निर्णय अभिलेख भयो।", { exact: true }).waitFor();
    await signals.screenshot({ path: path.join(artifacts, "automated-signals-ne.png") });
    console.log("English and Nepali quality periods and Nepali categorical triage passed.");
  } finally {
    await browser.close();
  }
}

main().catch((error) => { console.error(error.message); process.exitCode = 1; });
